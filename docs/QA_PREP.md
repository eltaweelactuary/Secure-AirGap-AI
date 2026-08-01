# Secure-AirGap-AI — Q&A Preparation

Anticipated judge questions, organized by theme, with prepared answers. Read through these before the session — you don't need to memorize word-for-word, but know the substance cold.

---

## On "Air-Gapped" Claims

**Q: If you're calling the Gemini API over the internet, how is this actually "air-gapped"?**

> "Fair challenge — we use 'air-gapped' to mean the *application and its data plane* are fully self-contained and require zero internal network dependencies. The only required egress is a single, well-known HTTPS endpoint to the model provider. In a real regulated deployment, that's a single firewall allow-rule an operator can audit and approve — completely different from today's typical setup, which requires access to a service account provisioning system, a Vertex AI control plane, and often a third-party SaaS backend with its own network footprint. We're minimizing the trust boundary to one endpoint, not claiming zero network access. A future iteration could swap in a locally-hosted open model for true zero-egress, and our architecture (a single `analyze_frames` function boundary) is deliberately structured to make that swap straightforward."

**Q: Could you actually run this with zero internet access at all?**

> "Not in the current version — it depends on the Gemini API for the vision/language model itself. But the architecture isolates that dependency behind one function boundary, so replacing it with a locally hosted open-weight vision-language model would not require rearchitecting the rest of the system: the Flask app, WebSocket layer, rate limiting, and health checks are all model-agnostic."

---

## On Technical Depth

**Q: What exactly did you build versus reuse from an existing project?**

> "We started from an earlier working prototype that proved the sign-translation concept, but it depended on a separate, employer-hosted cloud backend for the actual translation call — which contradicted an air-gapped deployment story. We rewrote the application to call Gemini directly, removed that dependency entirely, added rate limiting, payload validation, an optional access-key gate, a health-check endpoint, non-root Docker execution, and fixed a genuine concurrency bug in the original WebSocket handling where one user's translation result could be delivered to a different user's session. All of this is documented commit-by-commit in `CHANGELOG.md` in our repository — we included that specifically so this is auditable, not just asserted."

**Q: What happens if two people use this at the same time — does it scale?**

> "Each Socket.IO connection is handled independently and keyed by its own session ID, so results are correctly isolated per-user — that was actually a bug we fixed from the original code. For horizontal scaling beyond a single process, the current single-worker Gunicorn/eventlet setup would need to move to a shared session store (e.g. Redis) if you wanted true multi-instance scaling, but for anything up to moderate concurrent load on one host, this holds up as-is."

**Q: Why Flask + Socket.IO instead of a more 'modern' async framework?**

> "Two reasons: first, this needed to be something a DevOps team could reason about and deploy quickly, and Flask + Gunicorn + eventlet is an extremely well-understood, boring-in-a-good-way production stack. Second, we prioritized getting the security and operability layers right — rate limiting, health checks, non-root containers — over framework novelty. We'd happily discuss a FastAPI/async rewrite as a next step if given more time."

---

## On Security

**Q: What if someone leaks the Gemini API key?**

> "The key is never in source code — it's injected purely via environment variable, documented in `.env.example` with real secrets excluded via `.gitignore`. If a key is compromised, the operational fix is the same as any API key: revoke it in Google AI Studio and rotate it, with zero code changes needed since it's read from the environment at process start."

**Q: What stops someone from spamming your API and running up a huge Gemini bill?**

> "Three layers: a hard payload-size cap that rejects oversized frames before decode, a sliding-window rate limiter per client (IP, socket session, or access key) capped at 30 requests/minute by default, and — for shared or public-facing deployments — the optional `APP_ACCESS_KEY` gate that requires a shared secret before any request is even processed."

**Q: Do you store any of the video/images?**

> "No. Frames are decoded into memory, sent to the model, and discarded. There is no database, no disk write, no logging of image content — only metadata like processing time and frame counts."

---

## On Business/Impact

**Q: Who would actually use this?**

> "Any organization needing to add AI capability inside a data-sovereignty-constrained environment — banks, insurers, government agencies, and healthcare providers are the clearest examples. The specific feature we demoed (sign language translation) targets accessibility for the deaf and hard-of-hearing community inside those same regulated organizations, e.g. a bank's in-branch customer service kiosk that can't send video to arbitrary cloud services."

**Q: Is this idea currently sold commercially anywhere?**

> "No — to be clear, this specific implementation, packaged this way as a minimal-dependency, self-contained deployment pattern, was built for this hackathon. It's derived from an internal proof-of-concept we had previously explored in a different architectural form, but the on-prem, single-dependency packaging, the security hardening, and the DevOps tooling here are new work done for this submission."

**Q: How does this align with DORA metrics / practical DevOps impact?**

> "Directly: this reduces deployment lead time for AI features in constrained environments by removing the dependency-provisioning bottleneck (service accounts, IAM, separate backend deployments) that otherwise sits in the critical path. It also reduces change failure risk, because there's a single, auditable external call to reason about instead of a multi-hop chain of services that can each fail independently."

---

## On Scope / What's Missing

**Q: What would you build next if you had more time?**

> "Three things, in priority order: first, a pluggable model backend so a fully local open-weight vision-language model can replace Gemini for true zero-egress deployments. Second, a Redis-backed session/rate-limit store for real horizontal scaling across multiple container replicas. Third, automated CI — a GitHub Actions pipeline that builds the Docker image, runs the health check, and lints on every push, since right now verification was done manually."

**Q: Did you write automated tests?**

> "Not unit tests yet — verification so far was manual: confirming a clean dependency install, confirming the app imports without errors, and confirming the health endpoint returns 200 with the expected payload after a real boot. Given more time, the next step would be a pytest suite covering the rate limiter, payload validation, and the REST endpoints with a mocked Gemini client."

---

## Quick Reflexes (one-liners for rapid-fire questions)

- **"Is this open source?"** → "The repository is public on GitHub right now: `github.com/eltaweelactuary/Secure-AirGap-AI`."
- **"What license?"** → "No license file is currently attached — happy to add MIT or Apache-2.0 if that's expected for the open-source encouragement in the rules."
- **"How long did this take to build?"** → Be honest about your actual timeline; don't overstate.
- **"Can I try it myself?"** → "Yes — `git clone`, `cp .env.example .env`, add your own Gemini key, `docker compose up`."
