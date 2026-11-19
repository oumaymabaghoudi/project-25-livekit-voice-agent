# Project 25 — Real-Time Voice Reservation Agent

A complete, production-style voice appointment system built with **LiveKit Agents**,
**WebRTC**, **Python**, **FastAPI**, **SQLite**, **React**, and **n8n**.

A caller speaks naturally to an AI agent. The agent checks availability through a
FastAPI backend, repeats the details, asks for explicit confirmation, and only
then books the slot. When the call ends, the agent writes a local JSON report and
delivers it to n8n, which validates the shared secret and creates a CRM ticket in
the backend. If n8n is unavailable, the agent retries and falls back to the
backend CRM endpoint directly.

This README explains:

- what the project is trying to achieve;
- what is **working and verified right now**;
- how every part fits together;
- how to run, configure, test, and troubleshoot it;
- what is still incomplete or needs human/Production validation.

---

## Table of contents

1. [Project goals](#1-project-goals)
2. [What works correctly](#2-what-works-correctly)
3. [Architecture](#3-architecture)
4. [Repository map](#4-repository-map)
5. [Technology stack](#5-technology-stack)
6. [Prerequisites](#6-prerequisites)
7. [Quick start](#7-quick-start)
8. [Configuration](#8-configuration)
9. [API reference](#9-api-reference)
10. [Data model and idempotency](#10-data-model-and-idempotency)
11. [Voice agent behavior](#11-voice-agent-behavior)
12. [Frontend dashboard](#12-frontend-dashboard)
13. [n8n post-call automation](#13-n8n-post-call-automation)
14. [Reliability, retries, and fallback](#14-reliability-retries-and-fallback)
15. [Latency measurement](#15-latency-measurement)
16. [Testing and CI](#16-testing-and-ci)
17. [Security](#17-security)
18. [Troubleshooting](#18-troubleshooting)
19. [Known limitations and roadmap](#19-known-limitations-and-roadmap)
20. [Documentation index](#20-documentation-index)
21. [FAQ](#21-faq)
22. [Team](#team)

---

## 1. Project goals

### Product goal

Build a voice assistant that can handle a complete appointment-booking call
without a human operator:

1. Greet the caller and understand the request.
2. Collect the missing information one item at a time.
3. Check availability with a real backend.
4. Read the name, date, and time back to the caller.
5. Ask for explicit confirmation.
6. Book only after confirmation and a successful tool result.
7. Report the call to a CRM-style system after the session ends.

### Engineering goals

- **Low latency:** keep the streaming `STT + LLM TTFT + TTS TTFB` path as fast as
  possible, with a target of `<500 ms`.
- **Correct state ownership:** the LLM interprets meaning, but Python code owns
  validation, database writes, ids, time, and external effects.
- **Reliability:** agent tools degrade gracefully when the backend is down;
  post-call delivery retries and falls back.
- **Idempotency:** duplicate booking attempts and duplicate post-call deliveries
  must not create duplicate records.
- **Observability:** per-turn latency, post-call artifacts, transcripts, tool
  calls, and health endpoints make behavior inspectable.
- **Separation of concerns:** frontend, agent, backend, workflow, and tests are
  independent and can be run separately.
- **Honest reporting:** the repository reports measured results and open gaps
  instead of claiming unmet targets.

### Academic/demo goal

The project was built by **ISG Tunis — AI Engineering & Software Architecture**
for the 2026–2027 academic year as a demonstration of a complete real-time voice
agent system, not only a chat wrapper around an LLM.

---

## 2. What works correctly

The following behavior has been implemented and verified in this repository.

### Backend and database

- FastAPI runs on **port 8001** (port 8000 is intentionally left alone).
- `GET /health` returns database status, timezone `Africa/Tunis`, and API version
  `2.0.0`.
- Availability checks and booking writes go through SQLite at
  `agent/reservations.sqlite3`.
- Unique `(date, time)` prevents double booking.
- Validation returns `400` with stable codes such as `invalid_date`,
  `invalid_time`, `not_offered`, and `past`.
- CRM tickets use a unique `idempotency_key`; replaying a delivery returns the
  existing ticket instead of creating a duplicate.
- Session cookies, webhook secrets, CORS, and shared SQLite rate limits are in
  place.

### Voice agent

- The full streaming pipeline works: LiveKit Inference STT → LLM → TTS over
  WebRTC.
- `check_slot_availability(date, time)` and
  `book_reservation(name, date, time)` are registered tools.
- The agent restates details and requires explicit confirmation before booking.
- A real audio run through `lk agent debugger start --audio` checked availability,
  booked `Test Caller` for `2027-06-15 10:00`, and saved the reservation in
  SQLite.
- Browser-room sessions produced post-call artifacts with
  `close_reason = CR_PARTICIPANT_DISCONNECTED`, including transcript, tool calls,
  latency, usage, and non-secret agent config.

### Frontend

- The React dashboard lists reservations, shows live/backend status, and polls
  for updates while a call is active.
- The demo sign-in gate blocks **Start** until the passphrase is accepted.
- Start → LiveKit room → live transcript/status → End → reservation refresh has
  an automated browser test.
- The in-call console supports mute/unmute, microphone selection, transcript
  display, connection quality, and End call.
- The production build is code-split: the main application chunk is about
  **225 kB**, while LiveKit is loaded in separate chunks.

### n8n and post-call delivery

- The workflow `Project 25 - Reservation call follow-up` is importable from
  `n8n/workflow.json`.
- Webhook path: `POST http://127.0.0.1:5678/webhook/reservation-call`.
- The workflow validates `x-webhook-secret`, rejects bad secrets with `403`,
  branches on whether a reservation exists, and posts a CRM ticket to FastAPI.
- A live webhook test produced n8n execution **25** with status **Success**.
- The resulting CRM ticket is **id 11**, idempotency key
  `reservation-demo:job-demo-001`, source `n8n-reservation`.
- Replaying a payload does not create a duplicate ticket.
- If n8n is unreachable, the agent retries three times and posts directly to
  `/crm/tickets` with source `agent`.

### Tests and CI

- Backend/agent: **51 tests pass**.
- Ruff formatting and lint: clean.
- Frontend lint: **0 warnings, 0 errors**.
- Frontend typecheck/build: passes.
- Browser E2E: **2 tests pass**.
- GitHub Actions runs backend checks, frontend checks, and the Playwright E2E
  job on pushes to `main`/`feature/voice-agent` and PRs to `main`.

### Measured latency

Latency is instrumented and measured. The target is **not met**, but the numbers
are known and reproducible. See [Latency measurement](#15-latency-measurement).

---

## 3. Architecture

```mermaid
flowchart LR
    Browser[React dashboard :5173] <-->|WebRTC audio| LiveKit[LiveKit SFU]
    Browser -->|/api/* via Vite proxy| API[FastAPI :8001]
    API -->|sign JWT / dispatch agent| LiveKit
    LiveKit <-->|WebRTC audio| Agent[Python LiveKit agent]
    Agent -->|availability + booking tools| API
    API --> DB[(SQLite reservations / CRM tickets)]
    Agent -->|post-call report + webhook secret| N8N[n8n :5678]
    N8N -->|CRM ticket + webhook secret| API
    Agent -.->|fallback if n8n fails| API
    Agent --> Latency[(latency CSV / JSONL)]
```

### Call sequence

```text
Caller            Frontend         LiveKit          Agent             FastAPI
  |                 |                |                |                 |
  |-- Start ------->|                |                |                 |
  |                 |-- POST /token ---------------> |                 |
  |                 |                |                |-- dispatch ---->|
  |<============ WebRTC audio session =============>|                 |
  |-- "Book June 15 at 10:00" -------> |                |                 |
  |                 |                |-- transcript -->|                 |
  |                 |                |                |-- availability->|
  |                 |                |                |<---------- ok --|
  |<-- "Name, date, time... confirm?" -----------------|                 |
  |-- "Yes" ------->|                |                |                 |
  |                 |                |                |-- book -------->|
  |                 |                |                |<--- saved -----|
  |<-- "Booked." ---|                |                |                 |
  |-- End --------->|                |                |                 |
  |                 |                |-- session end ->|                 |
```

### Post-call sequence

```text
session end
  -> build SessionReport (transcript, tool calls, reservations, latency, config)
  -> write agent/post_call_artifacts/<session>.json
  -> POST n8n /webhook/reservation-call  (3 retries)
       -> n8n validates x-webhook-secret
       -> n8n branches: reservation / follow-up
       -> n8n POSTs /crm/tickets
  -> if n8n failed: POST /crm/tickets directly from the agent
  -> FastAPI enforces idempotency and stores the ticket
```

Key design decisions:

- **The backend owns state.** The model never writes to SQLite directly.
- **No success without a tool result.** The agent does not say a booking is
  confirmed unless `book_reservation` succeeded.
- **Room name = session id.** Every post-call artifact and CRM ticket can be
  traced to the LiveKit room.
- **Best-effort delivery.** Artifacts are written before network calls; delivery
  failures are logged, not fatal to the call.
- **Deterministic simulations.** `scenarios.yaml` pins the agent date and seeds
  an in-memory calendar for repeatable behavior tests.

---

## 4. Repository map

```text
project-25-livekit-voice-agent/
├── agent/                         Python agent + FastAPI backend
│   ├── src/
│   │   ├── agent.py                LiveKit worker, tools, prompts, session hooks
│   │   ├── api.py                  FastAPI app and all HTTP endpoints
│   │   ├── config.py               Agent/Api config from environment
│   │   ├── booking_store.py        SQLite schema, validation, persistence
│   │   ├── backend_client.py       Async HTTP client used by tools/post-call
│   │   ├── post_call.py            Report building and n8n/backend delivery
│   │   ├── latency.py              Per-turn latency recorder
│   │   ├── simulation.py           Deterministic simulation state/grading
│   │   ├── session_auth.py         HMAC signed demo session cookies
│   │   ├── rate_limit_store.py     Shared SQLite sliding-window limiter
│   │   └── crm_adapter.py          Optional generic CRM webhook mirror
│   ├── tests/                      51 pytest tests
│   ├── scripts/analyze_latency.py  Generates report + SVG charts
│   ├── scenarios.yaml              LiveKit text/audio simulation scenarios
│   ├── .env.example                Canonical agent/backend environment template
│   ├── pyproject.toml              Dependencies, Ruff, pytest config
│   └── Dockerfile                  Non-root production image
├── frontend/                      React + Vite dashboard
│   ├── src/App.tsx                 Dashboard shell and reservation overview
│   ├── src/components/VoicePanel.tsx      Join/leave LiveKit room
│   ├── src/components/AssistantSession.tsx In-call console
│   ├── src/components/SessionLogin.tsx    Demo passphrase form
│   ├── src/components/ReservationTable.tsx
│   ├── src/hooks/useReservations.ts
│   ├── e2e/                        Playwright spec + LiveKit stubs
│   └── playwright.config.ts
├── n8n/
│   ├── workflow.json               Importable post-call workflow
│   └── sample_payload.json         Representative webhook test payload
├── docs/                           Architecture, API, security, latency, testing
├── slides/                         Presentation deck (PPTX/PDF)
├── screenshots/                    Verification screenshots
├── .github/workflows/ci.yml        Backend, frontend, and E2E CI
└── README.md                       This file
```

Runtime files such as `agent/reservations.sqlite3`, `agent/rate_limits.sqlite3`,
`agent/post_call_artifacts/`, `.env.local`, and `.env.n8n` are local state and are
ignored by git.

---

## 5. Technology stack

| Layer | Technology |
| --- | --- |
| Voice transport | LiveKit WebRTC SFU |
| Agent framework | LiveKit Agents (Python) |
| STT | `assemblyai/universal-3-6-pro` via LiveKit Inference |
| LLM | `google/gemma-4-31b-it` via LiveKit Inference |
| TTS | `fishaudio/s2.1-pro` via LiveKit Inference |
| Noise cancellation | `ai-coustics` / `QUAIL_VF_S` |
| Turn taking | LiveKit Turn Detector + adaptive interruptions |
| Backend | FastAPI + Uvicorn |
| Database | SQLite (WAL mode) |
| Frontend | React 19 + Vite 8 + TypeScript |
| Frontend LiveKit UI | `@livekit/components-react` |
| Automation | n8n (Docker) |
| Tests | pytest, Playwright, LiveKit simulations |
| Lint/typecheck | Ruff, Oxlint, TypeScript |
| CI | GitHub Actions |

---

## 6. Prerequisites

- Python **3.10–3.14** (CI uses 3.12).
- [`uv`](https://docs.astral.sh/uv/) for Python dependency management.
- Node.js and npm (CI uses Node 22).
- Docker, or an existing n8n instance.
- A LiveKit Cloud project with `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and
  `LIVEKIT_API_SECRET`.
- LiveKit CLI `lk` for debugger and simulations.

Install the LiveKit CLI:

```bash
# Linux/macOS
curl -sSL https://get.livekit.io/cli | bash
```

```powershell
# Windows
winget install LiveKit.LiveKitCLI
```

If the installer cannot use `sudo`, download the release tarball and place `lk`
in `~/.local/bin`.

> **WSL note:** run the project commands from the Linux filesystem path
> `/home/msi/projects/project-25-livekit-voice-agent`. Windows `npm`/`uv` on a
> `\\wsl.localhost\...` UNC path can fail.

---

## 7. Quick start

### 7.1 Environment files

```bash
cd /home/msi/projects/project-25-livekit-voice-agent/agent
uv sync --dev
cp .env.example .env.local
# Fill in LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET.
```

Create the n8n environment at the repository root without printing the secret:

```bash
cd /home/msi/projects/project-25-livekit-voice-agent
SECRET=$(grep '^N8N_WEBHOOK_SECRET=' agent/.env.local | cut -d= -f2-)
printf 'N8N_WEBHOOK_SECRET=%s\nPROJECT25_BACKEND_URL=http://host.docker.internal:8001\nN8N_BLOCK_ENV_ACCESS_IN_NODE=false\n' "$SECRET" > .env.n8n
```

Use `http://172.17.0.1:8001` instead of `host.docker.internal` on plain Linux
Docker. Check the gateway with:

```bash
docker inspect project25-n8n --format '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}'
```

### 7.2 Backend

```bash
cd /home/msi/projects/project-25-livekit-voice-agent/agent
uv run uvicorn src.api:app --host 0.0.0.0 --port 8001
```

Verify:

```bash
curl http://127.0.0.1:8001/health
```

Expected:

```json
{"status":"ok","database":"ok","timezone":"Africa/Tunis","version":"2.0.0"}
```

Interactive API docs: `http://127.0.0.1:8001/docs`.

### 7.3 n8n

```bash
cd /home/msi/projects/project-25-livekit-voice-agent
docker run -d --name project25-n8n \
  --restart unless-stopped \
  -p 127.0.0.1:5678:5678 \
  -v project25_n8n_data:/home/node/.n8n \
  --env-file .env.n8n \
  -e N8N_BLOCK_ENV_ACCESS_IN_NODE=false \
  docker.n8n.io/n8nio/n8n
```

If the container already exists, use `docker start project25-n8n`.

Open the UI at **http://127.0.0.1:5678**, then either import
`n8n/workflow.json` through **Workflows → Import from File**, or use the CLI:

```bash
docker cp n8n/workflow.json project25-n8n:/tmp/workflow.json
docker exec project25-n8n n8n import:workflow --input=/tmp/workflow.json
docker exec project25-n8n n8n publish:workflow \
  --id=9f2c7a41-6b3e-4d8a-9c1f-2e5b7a9d0c4e
docker exec project25-n8n n8n list:workflow --active=true
```

Expected active workflow:

```text
9f2c7a41-6b3e-4d8a-9c1f-2e5b7a9d0c4e|Project 25 - Reservation call follow-up
```

Test it:

```bash
cd /home/msi/projects/project-25-livekit-voice-agent
SECRET=$(grep '^N8N_WEBHOOK_SECRET=' agent/.env.local | cut -d= -f2-)
curl -i -X POST http://127.0.0.1:5678/webhook/reservation-call \
  -H 'Content-Type: application/json' \
  -H "x-webhook-secret: $SECRET" \
  --data @n8n/sample_payload.json
```

A `200` response and a new `n8n-reservation` ticket in `/crm/tickets` mean the
full n8n path works.

### 7.4 Agent worker

```bash
cd /home/msi/projects/project-25-livekit-voice-agent/agent
uv run python src/agent.py dev
```

Alternative:

```bash
lk agent dev
```

For terminal-only voice debugging:

```bash
lk agent debugger start --audio
lk agent debugger say "Hi, I would like to book an appointment for June 15, 2027 at 10 AM."
lk agent debugger say "My name is Test Caller."
lk agent debugger say "Yes, that is correct. Please book it."
lk agent debugger stop --chat-history
```

> The debugger is console mode and does not emit LiveKit's `on_session_end`
> hook. Use a real browser room to test automatic post-call delivery.

### 7.5 Frontend

```bash
cd /home/msi/projects/project-25-livekit-voice-agent/frontend
npm install
npm run dev
```

Open **http://127.0.0.1:5173**. The Vite proxy forwards `/api` to
`http://127.0.0.1:8001`.

If Windows npm is picked up inside WSL, call the local Linux binary directly:

```bash
node node_modules/vite/bin/vite.js
```

---

## 8. Configuration

### LiveKit (required)

| Variable | Default | Purpose |
| --- | --- | --- |
| `LIVEKIT_URL` | none | LiveKit Cloud/self-hosted URL. |
| `LIVEKIT_API_KEY` | none | LiveKit API key. |
| `LIVEKIT_API_SECRET` | none | LiveKit API secret. |

### Voice pipeline

| Variable | Default |
| --- | --- |
| `LLM_MODEL` | `google/gemma-4-31b-it` |
| `STT_MODEL` | `assemblyai/universal-3-6-pro` |
| `STT_LANGUAGE` | `en` |
| `TTS_MODEL` | `fishaudio/s2.1-pro` |
| `TTS_VOICE` | `fa4c9eb3dccc4806b382b40d61c6b10a` |
| `STT_KEYTERMS` | `LiveKit` |
| `AGENT_CONFIG_LABEL` | `baseline-stable` |
| `AGENT_EXPRESSIVE` | `true` |
| `PREEMPTIVE_GENERATION_ENABLED` | `true` |
| `PREEMPTIVE_TTS` | `false` |
| `NOISE_CANCELLATION_MODEL` | `QUAIL_VF_S` |
| `AGENT_TODAY` | empty (uses `Africa/Tunis` today) |

`PREEMPTIVE_TTS=false` is the stable baseline; enabling it can fragment speech
on some providers.

### Backend, storage, and post-call

| Variable | Default | Purpose |
| --- | --- | --- |
| `BACKEND_URL` | `http://127.0.0.1:8001` | Agent tool requests. |
| `BACKEND_TIMEOUT_SECONDS` | `5` | Tool request timeout. |
| `RESERVATIONS_DB_PATH` | `agent/reservations.sqlite3` | SQLite DB override. |
| `LATENCY_CSV_PATH` | `agent/latency_turns.csv` | Per-turn latency CSV. |
| `LATENCY_SUMMARIES_PATH` | `agent/latency_summaries.jsonl` | Session summaries. |
| `POST_CALL_ENABLED` | `true` | Enables post-call report handling. |
| `POST_CALL_ARTIFACT_DIR` | `agent/post_call_artifacts` | Local report artifacts. |

### n8n and CRM

| Variable | Default | Purpose |
| --- | --- | --- |
| `N8N_WEBHOOK_URL` | empty | Agent-side n8n webhook URL. |
| `N8N_WEBHOOK_SECRET` | empty | Shared secret for n8n and `/crm/tickets`. |
| `PROJECT25_BACKEND_URL` | n8n container only | Backend URL used by n8n. Workflow fallback: `http://172.17.0.1:8001`. |
| `N8N_BLOCK_ENV_ACCESS_IN_NODE` | must be `false` | Allows n8n Code/HTTP nodes to read `$env`. |
| `CRM_WEBHOOK_URL` | empty | Optional generic CRM mirror. |
| `CRM_WEBHOOK_SECRET` | empty | Secret for the CRM mirror. |
| `CRM_WEBHOOK_HEADER` | `X-Webhook-Secret` | CRM mirror header name. |
| `CRM_WEBHOOK_TIMEOUT_SECONDS` | `10` | CRM mirror timeout. |
| `CRM_WEBHOOK_RETRIES` | `3` | CRM mirror retries. |

SQLite remains the durable store even when a CRM mirror is configured.

### API hardening

| Variable | Default | Purpose |
| --- | --- | --- |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | CORS allowlist. |
| `TOKEN_TTL_SECONDS` | `3600` | LiveKit token lifetime. |
| `DEMO_PASSPHRASE` | empty | Enables the demo sign-in gate. Empty = public `/token`. |
| `SESSION_SECRET` | generated per process | HMAC key for cookies. Set a stable value in production. |
| `SESSION_TTL_SECONDS` | `28800` | Cookie lifetime. |
| `SESSION_COOKIE_SECURE` | `false` | Set `true` over HTTPS. |
| `RATE_LIMIT_DB_PATH` | `agent/rate_limits.sqlite3` | Shared rate-limit DB. |
| `TOKEN_RATE_LIMIT` | `60` | `/token` and `/session` limit per minute. |
| `BOOKING_RATE_LIMIT` | `120` | `POST /reservations` limit per minute. |
| `CRM_RATE_LIMIT` | `120` | CRM route limit per minute. |
| `RATE_LIMIT_WINDOW_SECONDS` | `60` | Sliding window. |

### Frontend

| Variable | Default | Purpose |
| --- | --- | --- |
| `VITE_BACKEND_URL` | `http://127.0.0.1:8001` | Vite `/api` proxy target. |
| `VITE_API_BASE` | empty | Direct backend base; empty uses `/api`. |
| `E2E` | unset | Playwright sets `E2E=1` to alias LiveKit stubs. |

Secrets belong only in `agent/.env.local` and `.env.n8n`. Both are ignored by
git. Never commit, print, screenshot, or paste them into issues.

---

## 9. API reference

Base URL: `http://127.0.0.1:8001`. From the frontend, use `/api/...`; Vite strips
the `/api` prefix and proxies to FastAPI.

| Method | Path | Behavior |
| --- | --- | --- |
| `GET` | `/` | Service banner and docs link. |
| `GET` | `/health` | Health, DB check, timezone, version. |
| `GET` | `/docs` | Interactive Swagger UI. |
| `GET` | `/availability?date=YYYY-MM-DD&time=HH:MM` | Check a slot. |
| `GET` | `/reservations?session_id=...` | List reservations, newest first. |
| `POST` | `/reservations` | Create a reservation after validation. |
| `GET` | `/crm/tickets?limit=50` | List recent CRM tickets. Requires webhook secret when configured. |
| `POST` | `/crm/tickets` | Create/replay a CRM ticket. Requires webhook secret when configured. |
| `GET` | `/session` | Report whether the demo login is required and whether it is satisfied. |
| `POST` | `/session` | Accept `{"passphrase":"..."}` and set the signed cookie. |
| `POST` | `/logout` | Clear the session cookie. |
| `POST` | `/token` | Issue a scoped LiveKit room token and dispatch the agent. |

Validation codes: `name_required`, `name_too_long`, `invalid_date`,
`invalid_time`, `not_offered`, `past`.

Rate limits: `429` with `Too many requests. Please wait a moment.`

---

## 10. Data model and idempotency

### `reservations`

| Column | Meaning |
| --- | --- |
| `id` | Integer primary key. |
| `customer_name` | Normalized caller name (max 200 chars). |
| `date` | `YYYY-MM-DD` in `Africa/Tunis`. |
| `time` | One of `09:00`, `10:00`, `11:00`, `14:00`, `15:00`, `16:00`. |
| `session_id` | LiveKit room name that created the booking. |
| `created_at` | Creation timestamp. |

Unique constraint: `(date, time)`.

### `crm_tickets`

| Column | Meaning |
| --- | --- |
| `id` | Integer primary key. |
| `idempotency_key` | Unique delivery key. |
| `session_id` | LiveKit room/session. |
| `event` | Usually `call.completed`. |
| `summary` | Human-readable call summary. |
| `payload_json` | Full post-call report. |
| `source` | `agent`, `n8n-reservation`, `n8n-follow-up`, or `external-crm-adapter`. |
| `created_at` | Creation timestamp. |

Unique constraint: `idempotency_key`.

For post-call reports the key is:

```text
<session_id>:<job_id>   when a job id exists
<session_id>            otherwise
```

Replaying a key returns `200 {"created": false, ...}` and does not insert a new
row.

---

## 11. Voice agent behavior

### Conversation contract

The agent prompt enforces:

1. Ask for missing information one question at a time.
2. Never offer a slot before checking availability.
3. Restate name, date, and time.
4. Ask for explicit confirmation.
5. Call `book_reservation` only after confirmation.
6. Never claim success unless the tool returned success.
7. Keep answers short and suitable for speech.

### Tools

| Tool | Arguments | Behavior |
| --- | --- | --- |
| `check_slot_availability` | `date`, `time` | Calls `GET /availability` and returns a compact spoken result. |
| `book_reservation` | `name`, `date`, `time` | Calls `POST /reservations` after validation. |

### Stable pipeline

- LLM: `google/gemma-4-31b-it`
- STT: `assemblyai/universal-3-6-pro`
- TTS: `fishaudio/s2.1-pro`
- Noise cancellation: `QUAIL_VF_S`
- `PREEMPTIVE_GENERATION_ENABLED=true`
- `PREEMPTIVE_TTS=false`

The agent uses `AgentSession` hooks to record latency and to trigger
`post_call.handle_session_end` when a real LiveKit session closes.

### Simulations

Six deterministic scenarios live in `agent/scenarios.yaml`. They pin `today` to
`2026-11-11` and use an in-memory calendar, so tool behavior is repeatable.

```bash
cd agent
AGENT_TODAY=2026-11-11 lk agent simulate text --scenarios scenarios.yaml
AGENT_TODAY=2026-11-11 lk agent simulate audio --scenarios scenarios.yaml
AGENT_TODAY=2026-11-11 lk agent simulate audio --scenarios scenarios.yaml \
  --background-noise --low-quality-microphone
```

---

## 12. Frontend dashboard

### Before a call

- Reservation summary: total, today, upcoming, next appointment.
- Live/backend status indicators.
- Reservation table with Ref, Customer, Date, Time, and Booked columns.
- Refresh button and 5-second polling while a voice session is active.
- Demo passphrase login when `DEMO_PASSPHRASE` is configured.
- Sign out button.

### During a call

- Start button requests `/token` and joins the LiveKit room.
- `AssistantSession` is lazy-loaded only when needed.
- Live status: connecting → listening → thinking → speaking → failed/disconnected.
- Live timer and `BarVisualizer`.
- Mute/unmute and microphone selection.
- Live transcript from streaming transcriptions plus a legacy event fallback.
- Connection quality indicator.
- End call button disconnects the room.

### After a call

- The UI returns to the pre-call view.
- The reservation table is refreshed.
- A new post-call artifact/CRM ticket should be observable in the backend/n8n.

### Error handling

- `ErrorBoundary` prevents a LiveKit rendering error from blanking the dashboard.
- API requests have a 12-second timeout and surface FastAPI `detail` messages.
- Auth errors automatically clear an invalid session.

---

## 13. n8n post-call automation

Workflow name: **Project 25 - Reservation call follow-up**
Workflow ID: `9f2c7a41-6b3e-4d8a-9c1f-2e5b7a9d0c4e`

| Node | Purpose |
| --- | --- |
| `Call completed webhook` | Receives `POST /webhook/reservation-call`. |
| `Secret valid?` | Compares `x-webhook-secret` with `$env.N8N_WEBHOOK_SECRET`. |
| `Reject invalid secret` | Returns HTTP `403` for a missing/wrong secret. |
| `Validate and normalize` | Validates payload, resolves backend URL, normalizes fields. |
| `Has reservation?` | Routes to reservation or follow-up branch. |
| `Persist reservation CRM ticket` | POSTs a ticket with source `n8n-reservation`. |
| `Persist follow-up CRM ticket` | POSTs a ticket with source `n8n-follow-up`. |
| `Acknowledge webhook` | Returns `{ ok, idempotency_key, routed }`. |
| `Setup notes` | In-workflow instructions. |

Backend URL logic in the Code node:

```js
const rawBackendUrl =
  $env.PROJECT25_BACKEND_URL || 'http://172.17.0.1:8001';
```

Therefore `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` is required.

### Verified n8n result

- n8n execution **25** on **19 Nov 2026 23:40:33** — **Success**.
- CRM ticket **id 11** — `reservation-demo:job-demo-001`, source
  `n8n-reservation`.
- Wrong secret → `403` in n8n; missing/wrong secret → `401` in FastAPI.
- Replay → same ticket, no duplicate.

Historical failed executions from 17 Nov remain in the UI; they do not reflect
the current working path.

---

## 14. Reliability, retries, and fallback

Post-call delivery is designed to be best-effort and safe to retry:

1. The call report artifact is written to disk first.
2. The agent POSTs to n8n with `X-Webhook-Secret` and `X-Idempotency-Key`.
3. HTTP/connection failures retry three times with backoff `1s`, `2s`, `4s`.
4. If n8n still fails, the agent POSTs directly to FastAPI `/crm/tickets`.
5. FastAPI returns `201` for a new ticket and `200` for a replay.
6. An optional external CRM mirror can be configured via `CRM_WEBHOOK_URL`.

Verified failure behavior:

- With n8n unreachable, the agent logs three failed attempts and then creates a
  backend ticket with source `agent`.
- A duplicate webhook payload does not create a second ticket.
- A wrong webhook secret is rejected before any CRM write.

There is no durable queue; delivery is retried in-process only.

---

## 15. Latency measurement

### Target

```text
STT transcription + LLM time-to-first-token + TTS time-to-first-byte < 500 ms
```

This is a **per-stage pipeline** target. It does not include end-of-turn
detection, network capture, WebRTC transport, or playback.

### What is recorded

`agent/src/latency.py` writes one row per assistant turn to
`agent/latency_turns.csv`:

| Column | Meaning |
| --- | --- |
| `session_id` | LiveKit room name. |
| `turn` | Turn number within the session. |
| `stt_transcription_ms` | STT final transcript latency. |
| `end_of_turn_ms` | Turn-detector delay. |
| `llm_ttft_ms` | LLM time to first token. |
| `llm_ttfs_ms` | LLM time to first sentence. |
| `tts_ttfb_ms` | TTS time to first byte. |
| `playback_latency_ms` | Playback start latency when available. |
| `pipeline_ms` | STT + LLM TTFT + TTS TTFB. |
| `total_with_eou_ms` | Pipeline + end-of-turn. |
| `e2e_ms` | SDK-reported end-to-end latency. |
| `interrupted` | Whether the turn was interrupted. |
| `llm_model`, `stt_model`, `tts_model` | Models used for the turn. |

Per-session stats are appended to `agent/latency_summaries.jsonl`.

### How to collect a run

```bash
cd /home/msi/projects/project-25-livekit-voice-agent/agent
AGENT_CONFIG_LABEL=latency-test-1 \
LATENCY_CSV_PATH=latency_test1.csv \
uv run python src/agent.py dev
```

Then speak the same 10–15 turns in a real browser room, stop the agent with
Ctrl-C so the session summary is written, and analyze:

```bash
uv run python scripts/analyze_latency.py
```

The analyzer reads `latency_*.csv` and writes `docs/LATENCY_RESULTS.md` plus SVGs
under `docs/charts/`.

### Current measured result

A recent labeled run (`latency-test-1`, 12 turns across 2 browser sessions):

| Metric | Mean | Median | P95 |
| --- | ---: | ---: | ---: |
| STT transcription | 494.9 ms | 487.6 ms | 590.6 ms |
| End of turn | 864.8 ms | 526.0 ms | 2501.1 ms |
| LLM TTFT | 336.1 ms | 315.4 ms | 476.1 ms |
| TTS TTFB | 339.4 ms | 335.1 ms | 401.7 ms |
| **Pipeline (STT+LLM+TTS)** | **1170.3 ms** | **1137.0 ms** | **1417.9 ms** |
| End-to-end | 1825.1 ms | 1718.3 ms | 2913.9 ms |

Interpretation:

- The `<500 ms` pipeline target is **not achieved**.
- STT alone is already close to 500 ms on average.
- End-of-turn has large spikes around 2.5 s.
- `e2e_ms` includes endpointing, transport, and playback, so it is always larger
  than the model-stage sum.
- Historical CSVs predate the full recorder and are not comparable for STT or
  end-of-turn analysis.

### Optimization order

1. Measure the full breakdown with the current recorder.
2. Reduce LLM TTFT: shorter prompt, fewer tools, smaller/faster model.
3. Reduce TTS TTFB: voice/model choice; only disable expressive mode if quality
   remains acceptable.
4. Reduce end-of-turn delay: tune the turn detector, not the LLM.
5. Re-test with the same script, models, and hardware.
6. Listen carefully before enabling `PREEMPTIVE_TTS`.

---

## 16. Testing and CI

### Backend and agent

```bash
cd agent
uv run pytest -q
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
```

Latest result:

```text
51 passed in 1.97s
21 files already formatted
All checks passed!
```

Coverage includes: API routes, validation, booking duplicates, CRM secret and
idempotency, session auth, shared rate limits, post-call artifact/ticket
delivery, latency recording, simulation grading, and secret-free public config.

### Frontend

```bash
cd frontend
npm run lint
npm run build
```

Latest result:

```text
Found 0 warnings and 0 errors.
vite build: success
```

Main chunk: about **225 kB**; LiveKit chunks are split separately.

### Browser E2E

```bash
cd frontend
npm ci
npx playwright install --with-deps chromium
npm run test:e2e
```

Two tests cover:

1. join → book → disconnect → reservation refresh → pre-call view;
2. sign-in gate blocks Start until authenticated.

The API is mocked with Playwright routes and LiveKit is replaced with stubs via
`E2E=1`, so no LiveKit credentials or agent worker are needed.

On WSL without root access, `docs/TESTING.md` documents a `LD_LIBRARY_PATH`
workaround for missing Chromium libraries.

### CI

`.github/workflows/ci.yml`:

| Job | Steps |
| --- | --- |
| `backend` | `uv sync --dev --locked`, Ruff format/check, `pytest -q` |
| `frontend` | `npm ci`, `npm run lint`, `npm run build` |
| `e2e` | `npm ci`, Playwright Chromium, `npm run test:e2e`, upload report on failure |

Triggers: push to `main` or `feature/voice-agent`; pull request to `main`.

LiveKit simulations need cloud credentials and inference spend, so they run from
`.github/workflows/simulations.yml` on `main` pushes and manual dispatch, not on
every PR.

---

## 17. Security

- Secrets live in `agent/.env.local` and `.env.n8n`, both gitignored.
- LiveKit credentials are required; webhook/CRM/session secrets are optional but
  strongly recommended outside a local demo.
- `/crm/tickets` requires `x-webhook-secret` when `N8N_WEBHOOK_SECRET` is set.
- n8n `Secret valid?` returns `403` for a bad/missing header.
- `SessionManager` signs cookies with HMAC-SHA256 and checks expiry using
  `hmac.compare_digest`.
- `DEMO_PASSPHRASE` gates `POST /token`; unset means public demo mode.
- `SESSION_SECRET` should be a stable shared value in production; otherwise
  sessions invalidate on restart.
- CORS is restricted to `ALLOWED_ORIGINS`.
- Rate limits use a shared SQLite store on one host; use Redis/gateway for
  multiple hosts.
- SQL is parameterized; Pydantic validates request shapes and lengths.
- Post-call artifacts and transcripts can contain personal data: restrict access,
  define retention, and do not commit them.
- Production secret management should use AWS/GCP/Azure/Vault/GitHub Environment
  secrets rather than local env files.

See [docs/SECURITY.md](docs/SECURITY.md) for the full security model.

---

## 18. Troubleshooting

### `lk: command not found`

Install the LiveKit CLI or add `~/.local/bin` to `PATH`.

### Backend health fails

Check that Uvicorn is running on `8001` from `agent/`, not `8000`.

### Frontend shows backend offline

Check `VITE_BACKEND_URL`, the Vite proxy, and CORS `ALLOWED_ORIGINS`.

### n8n webhook returns `404`

The workflow is inactive or webhook registration has not propagated. Run:

```bash
docker exec project25-n8n n8n list:workflow --active=true
```

### n8n returns `403`

The `x-webhook-secret` header does not match the n8n environment. Compare
hashes without exposing secrets:

```bash
docker exec project25-n8n printenv N8N_WEBHOOK_SECRET | sha256sum
grep '^N8N_WEBHOOK_SECRET=' agent/.env.local | cut -d= -f2- | sha256sum
```

The hashes must match. Restart the backend after changing `.env.local` so it
reloads the secret.

### FastAPI returns `401 Invalid webhook secret`

The backend is using a different `N8N_WEBHOOK_SECRET` than the caller. Restart
the backend from `agent/` and retry.

### n8n cannot reach FastAPI

Inside Docker use the host gateway, not `127.0.0.1`. Use
`http://host.docker.internal:8001` on Docker Desktop or
`http://172.17.0.1:8001` on Linux Docker. Verify from the container:

```bash
docker exec project25-n8n wget -qO- http://172.17.0.1:8001/health
```

### n8n Code node cannot read `$env`

Set `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` in the container.

### Windows npm fails inside WSL

Use Linux Node/npm from the `/home/...` path, or call binaries directly:

```bash
node node_modules/vite/bin/vite.js
```

### Playwright cannot launch Chromium in WSL

Install browser dependencies with `npx playwright install --with-deps chromium`
if you have sudo. Without sudo, see the local-library workaround in
[docs/TESTING.md](docs/TESTING.md).

### Post-call did not run after `lk agent debugger stop`

The debugger does not emit `on_session_end`. Use a real LiveKit browser room, or
call `post_call.handle_session_end` with a real session report as the tests do.

### Latency looks high

Check `AGENT_CONFIG_LABEL`, model/voice settings, network conditions, and
`end_of_turn_ms` spikes. See [Latency measurement](#15-latency-measurement).

---

## 19. Known limitations and roadmap

### Remaining work

- Re-verify automatic post-call delivery with n8n enabled on a real browser room
  disconnect. The handler, artifact write, and backend ticket path are covered
  by tests; the n8n webhook path is verified with the sample payload.
- Human-only audio checks: microphone quality, echo, barge-in, and interruption
  behavior with a real microphone and headphones.
- Improve latency toward `<500 ms`. Current pipeline mean is about **1170 ms**.
- Add per-user accounts, authorization on reservation reads, and an audit log if
  the shared demo passphrase is not sufficient.
- Replace the SQLite rate-limit store with Redis/API gateway for multi-host
  deployments.
- Add encryption at rest for SQLite if personal data must be stored long-term.

### Deliberate non-goals for the current demo

- No durable delivery queue.
- No CRM vendor-specific integration; the adapter is a generic webhook.
- No caller identity beyond the room/session id.
- No caller-side audio quality measurement in automated tests.

See [docs/TESTING.md](docs/TESTING.md) for the manual checklist and
[docs/SECURITY.md](docs/SECURITY.md) for deployment gaps.

---

## 20. Documentation index

| Document | Purpose |
| --- | --- |
| [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) | System context, diagrams, data model, design decisions. |
| [docs/API.md](docs/API.md) | Full HTTP endpoint reference. |
| [docs/N8N.md](docs/N8N.md) | Post-call workflow setup and behavior. |
| [docs/TESTING.md](docs/TESTING.md) | Tests, simulations, E2E, manual checklist. |
| [docs/SECURITY.md](docs/SECURITY.md) | Secrets, auth, rate limits, production notes. |
| [docs/LATENCY.md](docs/LATENCY.md) | Metrics, target, collection, interpretation. |
| [docs/LATENCY_RESULTS.md](docs/LATENCY_RESULTS.md) | Generated report and charts. |
| [docs/WEBRTC.md](docs/WEBRTC.md) | Audio path, noise cancellation, turn taking. |
| [docs/PRESENTATION.md](docs/PRESENTATION.md) | Slide outline and talking points. |
| [docs/DEMO_CHECKLIST.md](docs/DEMO_CHECKLIST.md) | Demo script and fallbacks. |
| [n8n/README.md](n8n/README.md) | n8n Docker setup. |
| [agent/README.md](agent/README.md) | LiveKit agent starter notes. |

---

## 21. FAQ

### What does this project do?

It is a voice appointment reservation agent with a React dashboard, FastAPI
backend, SQLite persistence, and n8n post-call automation.

### Which voice stack is used?

LiveKit Agents with streaming STT, an LLM, and streaming TTS over WebRTC.

### How is a booking verified?

The agent calls `check_slot_availability`, reads the details back, asks for
explicit confirmation, then calls `book_reservation`.

### Where is data stored?

In `agent/reservations.sqlite3` by default. `RESERVATIONS_DB_PATH` overrides it.

### Why port 8001?

Port 8000 may be used by another local service. The project consistently uses
8001.

### How do I change the backend URL?

Set `BACKEND_URL` for the agent, `VITE_BACKEND_URL` for the frontend, and
`PROJECT25_BACKEND_URL` for n8n.

### How does n8n reach the backend?

Through `PROJECT25_BACKEND_URL`. It falls back to
`http://172.17.0.1:8001` in the workflow.

### What happens if n8n is down?

The agent retries three times, then posts directly to FastAPI `/crm/tickets`.

### How are duplicates prevented?

`reservations` has a unique `(date, time)` constraint and `crm_tickets` has a
unique `idempotency_key`.

### What does the post-call report contain?

Session metadata, transcript, tool calls, reservations, latency, usage, errors,
and non-secret agent configuration.

### Does the debugger trigger post-call automatically?

No. It is console mode. Use a real LiveKit room or the post-call handler tests.

### Is the `<500 ms` target achieved?

No. The recorded pipeline mean is about 1170 ms; the README reports the real
numbers.

### Is the project finished?

Feature-complete for the demo and automated checks, but not production-complete:
manual audio validation and latency optimization remain.

---

## Team

**ISG Tunis — AI Engineering & Software Architecture**

Academic Year: 2026–2027
