# Secure-AirGap-AI — Judges Presentation Deck

**DevOpsDays Cairo 2026 Hackathon · Team Takamol**
**Primary track:** Accelerate Development with AI & DevOps
**Supporting track:** Automate Deployment & Operations

> One `##` section is one slide. Use this as the source for PowerPoint, Google Slides, Marp, or Canva. Keep the deck to 10 slides and the spoken presentation to 10 minutes before the 5-minute demo.

---

## 1. Secure-AirGap-AI

### Local-first accessibility AI with controlled Gemini egress

**Egyptian Sign Language → Arabic text → Customer-service assistance**

- Team Takamol
- DevOpsDays Cairo 2026
- FastAPI · Docker · GitHub Actions · Prometheus · Grafana · Gemini

**Opening line:**
> “We built an accessibility service that is not only AI-enabled—it is deployable, observable, security-aware, and designed to survive the operational constraints of a real DevOps team.”

---

## 2. The Problem: Accessibility meets operational reality

### Deaf customers still face a communication gap

- Customer-service journeys often depend on a human interpreter or text-only interaction.
- Sign-language AI prototypes often stop at a model demo: no deployment story, no security controls, no monitoring, no cost protection.
- In regulated or operationally constrained environments, teams need a small, auditable trust boundary before they can adopt AI.

### Our challenge

Turn a real-time Egyptian Sign Language prototype into an **operable AI service**, not just a browser experiment.

---

## 3. The Solution: A local-first service, not a black box

### The user journey

1. The user signs in front of a browser camera.
2. Motion-gated frames are validated locally by the service.
3. Gemini returns a concise Arabic interpretation.
4. The user can correct the accumulated text.
5. A conversational assistant replies in Egyptian Arabic.

### What runs locally

- Browser workflow and user session
- FastAPI + Socket.IO runtime
- Prometheus metrics and Grafana dashboard
- Structured logs and Docker runtime

### What leaves the device

Only the **minimum inference payload** goes directly to Gemini over controlled HTTPS egress.

---

## 4. Architecture and trust boundary

```text
Browser Camera + Arabic UI
  │ authenticated Socket.IO / HTTPS
  ▼
FastAPI + Socket.IO
  ├─ validation · rate limits · free-tier governor
  ├─ JSON logs · /health · /metrics
  └─ Docker secret reader
  │ controlled direct HTTPS egress
  ▼
Google Gemini API

Local observability: Prometheus ◄── /metrics ──► Grafana
```

### The key principle

> “Local-first does not mean zero Internet. It means the product runtime and data plane are local, with one explicit, auditable external AI trust boundary.”

---

## 5. Free-tier AI engineering—not quota gambling

### Problem

A webcam can create an uncontrolled request loop that exhausts a free API tier during a live demo.

### Our controls

- Browser motion gating; one compressed frame only when movement is meaningful.
- Shared server-side Gemini request governor.
- Configurable minimum request interval and requests-per-minute ceiling.
- Small payload, pixel, frame-count, and text-length limits.
- Clear `429` recovery experience and Prometheus metric instead of hidden retries.

### Result

A predictable demonstration of **cost-aware, resilient AI operations**.

---

## 6. DevSecOps built into the delivery path

| Area | Evidence in the project |
|---|---|
| Secure runtime | Multi-stage image, non-root user, read-only filesystem, dropped capabilities |
| Secret handling | Docker secret mount; optional AWS Secrets Manager retrieval script; no key in image or Git |
| API security | Constant-time access-key verification for REST and Socket.IO handshake |
| Quality | Black, Flake8, Bandit, 21 pytest tests, 81.61% coverage |
| Supply chain | Trivy container scan gates GHCR publishing |
| Delivery | GitHub Actions publishes only after every gate succeeds |

**Say:** “The security controls are executable configuration and code—not presentation promises.”

---

## 7. Observability: prove the service is operable

### Dashboard signals

- Request throughput and HTTP status distribution
- p50 / p95 / p99 request latency
- Gemini translation and chat latency
- Active WebSocket sessions
- Translation result outcomes
- Errors by type
- Free-tier quota-protection events

### Alert rules ready for operational use

- Application not being scraped
- Free-tier protection activated

**Demo moment:** Open Grafana immediately after two successful requests.

---

## 8. DORA: evidence, not invented metrics

### What we can prove today

- **Deployment frequency evidence:** successful main-branch image publications in GitHub Actions.
- **Reliability signals:** runtime latency, error, and protection metrics in Prometheus/Grafana.

### What we do not fabricate

Lead time for change, change failure rate, and MTTR require real deployment and incident data.

### Production roadmap

Emit deployment and incident events into the observability platform to measure all four DORA metrics from real history.

---

## 9. Live demo: five minutes, one outcome

### We will show

1. `docker compose up --build -d`
2. `/api/v1/health` confirms readiness
3. A sign becomes Arabic text in the local UI
4. The user corrects and sends the text to the assistant
5. Grafana shows the operational evidence
6. GitHub Actions shows the delivery gates

### Business value

A reusable blueprint for accessibility AI services that need clear operational, security, and delivery discipline.

---

## 10. Why Team Takamol should win

### Innovation

Accessibility AI combined with deployable DevOps engineering.

### Practical impact

A real communication workflow for deaf users in customer-service contexts.

### Technical completeness

Secure FastAPI runtime, free-tier-aware AI, Docker secrets, CI quality gates, and live observability.

### Honest engineering

We identify the Gemini egress boundary and DORA limitations clearly rather than hiding them.

> “We are not asking you to trust a slide. We are showing a running, monitored, tested, and reproducible service.”

---

## 11. Thank you

**Secure-AirGap-AI**
Team Takamol · DevOpsDays Cairo 2026

GitHub: <https://github.com/eltaweelactuary/Secure-AirGap-AI>

**Questions?**
