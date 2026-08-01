# Secure-AirGap-AI — Presentation Script (20-Minute Session)

**DevOpsDays Cairo 2026 Hackathon — Pre-Final Evaluation**
Language: English (required by the hackathon rules for international judges)

> This is a word-for-word speaking script. Read it naturally, don't recite it robotically. Suggested timing is in brackets. Total target: ~12 minutes talking + ~5 minutes live demo + ~3 minutes Q&A buffer, inside the 20-minute slot.

---

## 0. Before You Start (30 seconds, not counted)

- Have the app already running locally or in Docker, tab open at `http://localhost:8080`
- Have a webcam ready and good lighting
- Have the GitHub repo open in another tab: `https://github.com/eltaweelactuary/Secure-AirGap-AI`
- Have `CHANGELOG.md` open in case a judge asks "what did you actually build vs. reuse"

---

## 1. Opening (1 minute)

> "Good [morning/afternoon], thank you for your time. My name is [name], and I'm presenting **Secure-AirGap-AI** for team [team name].
>
> Our project sits at the intersection of DevOps and AI, and it answers one specific question: **how do you deploy a real, production-grade AI feature inside a network that cannot talk to the public cloud?**
>
> This matters for banks, government agencies, defense, and healthcare providers — anywhere data sovereignty rules or security policy block outbound traffic to arbitrary cloud services."

---

## 2. The Problem (2 minutes)

> "Here's the pattern we kept running into: a team wants to add a Generative AI feature. To do that today, they usually end up wiring together a service account, a Vertex AI project, IAM roles, and often a separate backend service that itself talks to the AI provider.
>
> Every one of those pieces is a new secret to rotate, a new firewall rule to justify to a security team, and a new thing that can break in the CI/CD pipeline. In regulated environments, this can turn a two-day feature into a six-week infrastructure negotiation.
>
> We wanted to prove there's a simpler, more auditable way to do this — one that a DevOps team can actually ship into a locked-down network quickly and safely."

---

## 3. The Solution (2 minutes)

> "Secure-AirGap-AI is a real-time Egyptian Sign Language translation and chat assistant. But the feature itself is really a vehicle to demonstrate a deployment pattern: **the AI service has exactly one external dependency — the Gemini API itself.**
>
> No service account. No Vertex AI project. No separate SaaS backend in the middle. Authentication is a single environment variable: `GEMINI_API_KEY`. That's it.
>
> The entire application — the web UI, the WebSocket server, the translation logic, the chat assistant — runs in one container. `docker compose up`, and it's live."

---

## 4. Architecture Walkthrough (2 minutes)

> "Let me walk through the architecture quickly.
>
> The browser captures webcam frames and streams them over a WebSocket connection to our Flask + Socket.IO backend. That backend calls the Gemini API directly over HTTPS using the API key — that's the only outbound network call this service ever makes.
>
> We do not store any video or images. Frames are decoded, validated, sent to the model, and discarded immediately.
>
> On top of that, we layered real defensive engineering: per-client rate limiting using a sliding window, a hard payload size cap so we reject oversized or malicious uploads before they ever reach the model, and an optional shared-secret gate if you need to expose this on a shared network instead of a fully trusted one."

---

## 5. DevOps Engineering Applied (2 minutes)

> "This is where the DevOps half of the theme comes in. It's not enough for this to work — it has to be operable.
>
> The Docker image runs as a non-root user, and it exposes a `HEALTHCHECK` that we wire into both Docker Compose and, in a real pipeline, into a Kubernetes readiness probe or a CI smoke test.
>
> We expose a dedicated `/api/v1/health` endpoint that reports whether the Gemini key is configured, which models are active, and whether the optional access gate is enabled — so an operator or a monitoring system can verify the deployment without guessing.
>
> Configuration is entirely environment-variable driven, documented in a committed `.env.example`, with a `.gitignore` that guarantees real secrets never get committed.
>
> And importantly — this wasn't the state of the project when we started. We inherited an earlier prototype that actually depended on a separate, employer-hosted cloud backend, which completely broke the air-gapped story. We re-architected it to remove that dependency, and along the way we found and fixed a real concurrency bug where translation results could leak between different users' sessions under load. That's documented in full in our `CHANGELOG.md`, which we're including specifically so the technical implementation is auditable, not just claimed."

---

## 6. Transition to Live Demo (30 seconds)

> "Let me show you this running live right now rather than just describing it."

*(Switch to the running application. Follow `DEMO_PLAN.md` from here.)*

---

## 7. Live Demo (5 minutes)

*(Follow `DEMO_PLAN.md` step by step. Narrate what you're doing as you do it.)*

---

## 8. Closing / Why We Should Win (1 minute)

> "To summarize: Secure-AirGap-AI is a fully working prototype — not slides, not a mockup — that demonstrates a deployment pattern any DevOps team can apply: minimize external dependencies for AI features down to the model API itself, and treat the rest — rate limiting, health checks, secrets hygiene, containerization — as non-negotiable engineering, not an afterthought.
>
> It's directly relevant to a real, recurring problem in regulated industries, and everything we're showing you today is running code, in a public repository, with a documented history of what we changed and why.
>
> Thank you — we're happy to take your questions."

---

## 9. Timing Cheat Sheet

| Section | Target time | Running total |
|---|---|---|
| Opening | 1 min | 1 min |
| The Problem | 2 min | 3 min |
| The Solution | 2 min | 5 min |
| Architecture | 2 min | 7 min |
| DevOps Engineering | 2 min | 9 min |
| Transition | 0.5 min | 9.5 min |
| **Live Demo** | 5 min | 14.5 min |
| Closing | 1 min | 15.5 min |
| **Q&A buffer** | ~4.5 min | 20 min |

If a judge interrupts with a question mid-flow, answer briefly and continue — don't derail the whole script. See `QA_PREP.md` for likely questions.
