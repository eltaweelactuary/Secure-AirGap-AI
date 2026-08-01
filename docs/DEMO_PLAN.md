# Secure-AirGap-AI — Live Demo Plan

**Target duration: 5 minutes.** Rehearse this at least twice before the actual evaluation — timing slips fast when live software is involved.

---

## Pre-Demo Checklist (do this before the call starts)

- [ ] `GEMINI_API_KEY` is set in `.env` with a valid, working key (test it beforehand — don't discover a quota/billing issue live)
- [ ] Run `docker compose up --build` once beforehand so the image is already built (avoids a slow build live)
- [ ] Confirm webcam permissions are granted in the browser you'll present from
- [ ] Confirm good, even lighting on your hands/face for the sign-language demo
- [ ] Close unrelated browser tabs and silence notifications
- [ ] Have a backup plan: a short screen recording of a successful run, in case the live camera or network fails during the call
- [ ] Know your machine's local IP / confirm `localhost:8080` works, not just an internal Docker network address

---

## Step 1 — Show the One-Command Startup (45 seconds)

**Say:** "This is the entire deployment. One file for configuration, one command to run it."

**Do:**
1. Show `.env` (with the real key redacted/blurred if screen-sharing, or just describe it) — point out it's just `GEMINI_API_KEY=...`
2. Run (or show already running): `docker compose up --build`
3. Point out the container starting, and that it's running as a non-root user (mention it, don't necessarily prove it live unless asked)

---

## Step 2 — Prove the Health Check (30 seconds)

**Say:** "Before we touch the UI, here's the health endpoint any CI pipeline or orchestrator would probe."

**Do:**
1. Open `http://localhost:8080/api/v1/health` in a new tab, or run:
   ```bash
   curl http://localhost:8080/api/v1/health
   ```
2. Point out the JSON response: `"status": "online"`, `"gemini_configured": true`, model names, and `"access_key_required"`.

---

## Step 3 — Open the App UI (30 seconds)

**Say:** "Now the actual application — sign language translation and an assistant chat, side by side."

**Do:**
1. Navigate to `http://localhost:8080`
2. Point out the WebSocket status dot turning green ("connected")
3. Briefly describe the layout: video feed on the right, chat sidebar on the left (RTL layout)

---

## Step 4 — Live Sign Translation (2 minutes)

**Say:** "I'll perform a few signs now, and you'll see the translation appear in real time."

**Do:**
1. Click "▶ تشغيل الترجمة" (Start Translation)
2. Perform 2–3 simple, clear gestures (practice these in advance — e.g., "thank you," "yes," "help")
3. Point out the live word appearing with the flash animation and the latency badge (`⚡ Xms`) in the corner
4. Let the recognized words accumulate into the sentence box

**If a sign isn't recognized:** don't panic — say "the model didn't catch that one clearly, let me try again" and retry. This is normal and shows honesty, not weakness.

---

## Step 5 — Chat Assistant Response (1 minute)

**Say:** "Once the sentence is built, it gets sent to the assistant, which replies conversationally."

**Do:**
1. Either wait for auto-send (4 seconds of stillness) or click "📨 إرسال للشات" manually
2. Show the user message appearing, then the typing indicator, then the word-by-word streamed reply

---

## Step 6 — (Optional, if time remains) Prove Statelessness (30 seconds)

**Say:** "Because there's no external state, I can kill this container and bring it back up with zero data loss or reconfiguration."

**Do:**
1. `docker compose down`
2. `docker compose up -d`
3. Refresh the browser — show it reconnects and works identically

*(Skip this step if you're running short on time — it's a nice-to-have, not essential.)*

---

## Fallback Plan — If the Live Demo Fails

Network hiccups and webcam issues happen during live judging. Have ready:
- A **30–60 second screen recording** of a successful run, narrated the same way, ready to play instantly
- The **REST API** as a fallback if WebSocket fails:
  ```bash
  curl -X POST http://localhost:8080/api/v1/translate \
    -H "Content-Type: application/json" \
    -d '{"images_base64": ["<base64 webp image>"]}'
  ```
- If Gemini itself is down/quota-exhausted: show the `429 Quota Exceeded` handling path and explain the retry/backoff behavior — turns a failure into a demonstration of resilience

---

## Post-Demo Line

**Say:** "That's the full loop — camera to translation to conversational reply, in a container with a single external dependency. Happy to go deeper into any part of the stack in questions."
