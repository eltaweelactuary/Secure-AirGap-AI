# Secure-AirGap-AI — Judges Presentation Deck

**DevOpsDays Cairo 2026 Hackathon · Team Takamol**
**Primary track:** Accelerate Development with AI & DevOps
**Supporting track:** Automate Deployment & Operations

> One `##` section is one slide. Use this as the source for PowerPoint, Google Slides, Marp, or Canva. Keep the deck to 10 slides and the spoken presentation to 10 minutes before the 5-minute demo.

---

## 1. Secure-AirGap-AI

### On-device accessibility AI — zero external AI API

**Egyptian Sign Language → local recognition → Arabic text → customer-service assistance**

- Team Takamol
- DevOpsDays Cairo 2026
- FastAPI · Docker · GitHub Actions · Prometheus · Grafana · MediaPipe Hands (on-device)

**Opening line:**
> "We built an accessibility service that recognizes sign language entirely on the user's device, with zero external AI API, zero API key, and a full DevSecOps platform around it."

---

## 2. The Problem: Accessibility meets operational reality

### Deaf customers still face a communication gap

- Customer-service journeys often depend on a human interpreter or text-only interaction.
- Sign-language AI prototypes often stop at a model demo: no deployment story, no security controls, no monitoring — and frequently a hidden dependency on a paid external AI API.
- Teams need a solution with **no secrets to leak and no external quota to run out of** before they can adopt it broadly.

### Our challenge

Turn a real-time Egyptian Sign Language prototype into an **operable, zero-dependency AI service** — not a wrapper around someone else's model.

---

## 3. The Solution: On-device recognition, not a black box

### The user journey

1. The user signs in front of a browser camera.
2. MediaPipe Hands extracts 21 hand landmarks **entirely inside the browser**.
3. The landmarks become a small tensor, matched locally against a tensor dictionary.
4. The recognized word appears instantly; the user can correct the accumulated text.
5. A local, deterministic Egyptian-Arabic reply engine responds — no AI model call.

### What runs where

- **On-device (browser):** camera capture, hand-landmark extraction, tensor matching — nothing leaves the device.
- **Locally (FastAPI + Docker):** authentication, rate limiting, the reply dictionary, Prometheus metrics, Grafana dashboards.
- **Externally:** nothing. There is no third AI-provider dependency in this architecture.

---

## 4. Architecture and trust boundary

```text
Browser Camera + MediaPipe Hands (on-device)
  │  21 landmarks → 63-value tensor → local dictionary match
  │  ONLY the matched word label leaves this step
  ▼
FastAPI (local platform)
  ├─ access-key auth · rate limits
  ├─ JSON logs · /health · /metrics
  └─ local rule-based Egyptian-Arabic reply dictionary

Local observability: Prometheus ◄── /metrics ──► Grafana
```

### The key principle

> "There is no external AI trust boundary to explain, because there is no external AI call. The entire recognition pipeline is auditable in this repository."

---

## 5. Engineering for zero dependency, not quota gambling

### Problem this avoids entirely

External AI APIs mean rate limits, billing, outages, and a key that can leak. A live demo that depends on all of that is fragile.

### Our approach

- On-device MediaPipe Hands: the runtime and model are vendored in the image, served by our own backend, zero CDN calls at runtime.
- A small, auditable local tensor dictionary — extendable with two lines of code, no training pipeline.
- A deterministic local reply dictionary: same input, same output, always, with no cost.
- Per-client rate limiting on the `/chat` endpoint purely to prevent local abuse — not quota protection, because there is no quota.

### Result

A demo that **cannot fail due to an external API outage, quota limit, or billing issue** — because none exists.

---

## 6. DevSecOps built into the delivery path

| Area | Evidence in the project |
|---|---|
| Secure runtime | Multi-stage image, non-root user, read-only filesystem, dropped capabilities |
| Secret handling | **None exist.** No AI-provider key anywhere in code, image, or CI. |
| API security | Constant-time access-key verification for the `/chat` route |
| Quality | Black, Flake8, Bandit, automated pytest suite with coverage |
| Supply chain | Trivy container scan gates GHCR publishing |
| Delivery | GitHub Actions publishes only after every gate succeeds; a separate workflow deploys a guarded static demo to GitHub Pages |

**Say:** "The security controls are executable configuration and code — and there is structurally nothing left to leak."

---

## 7. Observability: prove the service is operable

### Dashboard signals

- Request throughput and HTTP status distribution
- p50 / p95 / p99 request latency
- Local reply-dictionary match rate
- Errors by type (auth failures, rate limits)

### Alert rules ready for operational use

- Application not being scraped
- Elevated error rate

**Demo moment:** Open Grafana immediately after a couple of successful recognitions.

---

## 8. DORA: evidence, not invented metrics

### What we can prove today

- **Deployment frequency evidence:** successful main-branch image publications in GitHub Actions.
- **Reliability signals:** runtime latency and error metrics in Prometheus/Grafana.

### What we do not fabricate

Lead time for change, change failure rate, and MTTR require real deployment and incident data.

### Production roadmap

Emit deployment and incident events into the observability platform to measure all four DORA metrics from real history; grow the on-device tensor dictionary with community-validated signs.

---

## 9. Live demo: five minutes, one outcome

### We will show

1. `docker compose up --build -d` (no API key setup step — there is none)
2. `/api/v1/health` confirms readiness
3. A sign becomes a recognized word in the local UI, entirely on-device
4. Open the browser Network tab to prove zero external calls during recognition
5. The local reply dictionary answers instantly
6. Grafana and GitHub Actions show the operational and delivery evidence

### Business value

A reusable blueprint for accessibility AI services with **no ongoing inference cost, no vendor lock-in, and nothing to leak**.

---

## 10. Why Team Takamol should win

### Innovation

On-device accessibility AI, engineered as a real platform rather than a thin API wrapper.

### Practical impact

A real communication workflow for deaf users in customer-service contexts, usable with no Internet connection at all once the image is built.

### Technical completeness

Secure FastAPI runtime, on-device recognition engine, Docker platform, CI quality gates, and live observability.

### Honest engineering

We identify DORA limitations clearly rather than hiding them, and we do not overclaim the size of the demonstration gesture dictionary.

> "We are not asking you to trust a slide. We are showing a running, monitored, tested, reproducible service with zero external AI dependency."

---

## 11. Thank you

**Secure-AirGap-AI**
Team Takamol · DevOpsDays Cairo 2026

GitHub: <https://github.com/eltaweelactuary/Secure-AirGap-AI>

**Questions?**
