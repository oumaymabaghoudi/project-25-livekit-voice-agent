# Project 25 - Real-Time Low-Latency Voice Reservation Agent

A production-style appointment reservation assistant built with LiveKit Agents,
WebRTC, Python, FastAPI, SQLite, React, and n8n.

The agent holds a voice conversation, checks availability through a FastAPI
backend, reads the details back, asks for explicit confirmation, and only then
writes the reservation. When a call ends, the agent builds a call report and
delivers it to n8n for post-call CRM automation. If n8n is unavailable, the
agent retries and falls back to the backend CRM endpoint.

This README records what was implemented, how to run it, what was actually
verified, and what is still left.

## 1. Project overview

The main flow is:

1. The browser joins a LiveKit room and talks to the Python agent.
2. The agent uses streaming STT, an LLM, and streaming TTS.
3. Booking tools call the FastAPI backend on `http://127.0.0.1:8001`.
4. FastAPI validates the request and persists it in SQLite.
5. At session end, the agent writes a JSON artifact locally.
6. The agent sends the report to n8n.
7. n8n authenticates the call and posts a CRM ticket to FastAPI.
8. If n8n fails, the agent posts directly to FastAPI as a fallback.

The project is intentionally small enough to run locally but structured like a
real system: separate API, agent, frontend, workflow, tests, and operational
docs.

## 2. What was completed in this pass

Completed and verified:

- FastAPI is running on port `8001` with the real database at
  `agent/reservations.sqlite3`.
- The old temporary validation backend on `8001` was stopped. Port `8000` was
  not touched.
- Backend URL is configurable and consistently defaults to `8001`:
  - agent tools use `BACKEND_URL`;
  - the Vite proxy uses `VITE_BACKEND_URL` or `BACKEND_URL`;
  - n8n uses `PROJECT25_BACKEND_URL`;
  - docs and examples were updated.
- the n8n webhook secret is supplied through `N8N_WEBHOOK_SECRET`; no secret
  is committed to git.
- the n8n workflow validates `x-webhook-secret`, reads `PROJECT25_BACKEND_URL`,
  and posts to `/crm/tickets`.
- A real audio conversation was driven through the full STT-LLM-TTS pipeline
  with `lk agent debugger start --audio`.
- The agent checked availability and booked `Test Caller` on `2027-06-15` at
  `10:00`. The reservation is in the real SQLite database.
- Post-call delivery was exercised with the real console session report. n8n
  accepted the report and created exactly one CRM ticket with source
  `n8n-reservation`.
- Replaying the same post-call payload did not create a duplicate ticket.
- Fallback was tested with an unreachable n8n URL: the agent retried three
  times, then posted to FastAPI `/crm/tickets` and received `201`.
- Backend tests pass: `41 passed`.
- Ruff formatting and lint checks pass.
- Frontend lint passes with zero warnings and zero errors.
- Frontend production build succeeds.
- Root README was rewritten with setup, architecture, verification results, and
  remaining work.

Important limitation: `lk agent debugger` runs the agent in console mode and
does not emit the LiveKit server's `on_session_end` hook. The post-call handler
was therefore invoked with the real console session report. A real browser room
call is still the remaining test for automatic post-call delivery on disconnect.

## 3. Architecture

```mermaid
flowchart LR
    Browser[React frontend] <-->|WebRTC audio| LiveKit[LiveKit SFU]
    LiveKit <-->|WebRTC audio| Agent[Python agent]
    Browser -->|GET /token| API[FastAPI :8001]
    Agent -->|availability and booking tools| API
    API --> DB[(SQLite)]
    Agent -->|post-call report| N8N[n8n :5678]
    N8N -->|x-webhook-secret + CRM ticket| API
    Agent -.->|fallback if n8n fails| API
```

Key components:

- `agent/src/agent.py`: LiveKit agent, tools, voice pipeline, session hooks.
- `agent/src/api.py`: FastAPI app, token endpoint, reservations, CRM tickets.
- `agent/src/booking_store.py`: SQLite schema, validation, persistence.
- `agent/src/backend_client.py`: async HTTP client with retries and fallback.
- `agent/src/post_call.py`: report building and n8n/backend delivery.
- `agent/src/latency.py`: per-turn latency recording.
- `frontend/`: React dashboard and LiveKit room UI.
- `n8n/workflow.json`: importable post-call workflow.
- `docs/`: architecture, API, testing, security, latency, and demo docs.

## 4. Repository layout

```text
agent/                     Python agent and FastAPI backend
  src/agent.py             LiveKit voice agent entrypoint
  src/api.py               FastAPI app
  src/booking_store.py     SQLite persistence and validation
  src/backend_client.py    Async HTTP client with retries
  src/post_call.py         Session report and n8n/backend delivery
  src/latency.py           Latency recorder
  src/simulation.py        Deterministic simulation state
  tests/                   pytest suite
  scenarios.yaml           Booking simulation scenarios
  reservations.sqlite3     Local runtime database (not committed)
frontend/                  React + Vite dashboard
n8n/                       Workflow, sample payload, setup notes
docs/                      Architecture, API, testing, security, latency
```

## 5. Prerequisites

- Python `3.10` to `3.14`.
- `uv` for Python dependency management.
- Node.js and npm for the frontend.
- Docker for n8n, or an existing n8n instance.
- LiveKit Cloud project with a URL, API key, and API secret.
- LiveKit CLI (`lk`) for debugger and simulations.

Linux/macOS:

```bash
curl -sSL https://get.livekit.io/cli | bash
```

Windows:

```powershell
winget install LiveKit.LiveKitCLI
```

If the Linux installer cannot use `sudo`, download the release tarball and place
`lk` in `~/.local/bin`.

## 6. Quick start

### 6.1 Backend on port 8001

```bash
cd agent
uv sync --dev
cp .env.example .env.local
# Fill in LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET.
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

### 6.2 n8n

```bash
docker run -d --name project25-n8n \
  --restart unless-stopped \
  -p 127.0.0.1:5678:5678 \
  -v project25_n8n_data:/home/node/.n8n \
  --env-file .env.n8n \
  -e N8N_BLOCK_ENV_ACCESS_IN_NODE=false \
  docker.n8n.io/n8nio/n8n
```

`.env.n8n` must contain:

```bash
N8N_WEBHOOK_SECRET=replace-with-a-long-random-value
PROJECT25_BACKEND_URL=http://172.17.0.1:8001
```

On Docker Desktop, `http://host.docker.internal:8001` may be used instead.

Use the same `N8N_WEBHOOK_SECRET` in `agent/.env.local`.

Import and publish:

```bash
docker cp n8n/workflow.json project25-n8n:/tmp/workflow.json
docker exec project25-n8n n8n import:workflow --input=/tmp/workflow.json
docker exec project25-n8n n8n publish:workflow \
  --id=9f2c7a41-6b3e-4d8a-9c1f-2e5b7a9d0c4e
```

Then enable the workflow in the n8n UI. The workflow reads `N8N_WEBHOOK_SECRET`
from the n8n container environment, so no credential has to be created manually.

### 6.3 Agent worker

```bash
cd agent
uv run python src/agent.py dev
```

Or use the LiveKit CLI:

```bash
lk agent dev
```

### 6.4 Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. The Vite proxy forwards `/api` to
`http://127.0.0.1:8001` by default.

If `npm` resolves to a Windows install inside WSL and fails on a UNC path, use a
Linux Node installation or call the local binary directly:

```bash
node node_modules/vite/bin/vite.js
```

## 7. Configuration

Copy `agent/.env.example` to `agent/.env.local`.

| Variable | Default | Purpose |
| --- | --- | --- |
| `LIVEKIT_URL` | none | LiveKit Cloud or self-hosted URL. |
| `LIVEKIT_API_KEY` | none | LiveKit API key. |
| `LIVEKIT_API_SECRET` | none | LiveKit API secret. |
| `BACKEND_URL` | `http://127.0.0.1:8001` | FastAPI base URL used by agent tools. |
| `BACKEND_TIMEOUT_SECONDS` | `5` | Tool request timeout. |
| `RESERVATIONS_DB_PATH` | `agent/reservations.sqlite3` | Optional SQLite override. |
| `N8N_WEBHOOK_URL` | empty | Optional n8n webhook. |
| `N8N_WEBHOOK_SECRET` | empty | Shared webhook secret. |
| `PROJECT25_BACKEND_URL` | `http://172.17.0.1:8001` | Backend URL used inside the n8n container (workflow fallback). |
| `VITE_BACKEND_URL` | `http://127.0.0.1:8001` | Vite proxy target. |
| `ALLOWED_ORIGINS` | `http://localhost:5173,http://127.0.0.1:5173` | CORS allowlist. |
| `TOKEN_TTL_SECONDS` | `3600` | LiveKit token lifetime. |
| `PREEMPTIVE_TTS` | `false` | Keep false for stable audio. |
| `AGENT_TODAY` | empty | Pins the agent date for simulations. |

Secrets belong only in `.env.local` or the n8n environment. They are ignored by
git and must never be committed.

## 8. n8n post-call automation

The workflow is `n8n/workflow.json`.

Flow:

1. `Call completed webhook` receives `POST /webhook/reservation-call`.
2. The `Secret valid?` node compares `x-webhook-secret` with `$env.N8N_WEBHOOK_SECRET`.
3. `Validate and normalize` validates the payload and resolves the backend URL.
4. `Has reservation?` routes to the reservation or follow-up branch.
5. The matching HTTP Request node posts to `PROJECT25_BACKEND_URL/crm/tickets`.
6. `Acknowledge webhook` returns a JSON acknowledgement.

The Code node uses:

```js
const rawBackendUrl =
  $env.PROJECT25_BACKEND_URL || 'http://172.17.0.1:8001';
```

Therefore `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` must be set in the n8n container.

## 9. API and data model

Main endpoints:

| Method | Path | Purpose |
| --- | --- | --- |
| `GET` | `/health` | Health and database check. |
| `GET` | `/` | Service banner. |
| `POST` | `/token` | Issue a LiveKit room token. |
| `GET` | `/availability` | Check a date/time slot. |
| `GET` | `/reservations` | List reservations. |
| `POST` | `/reservations` | Create a reservation. |
| `POST` | `/crm/tickets` | Persist a CRM ticket. |
| `GET` | `/config` | Non-secret public configuration. |

SQLite tables:

- `reservations`: `id`, `customer_name`, `date`, `time`, `session_id`,
  `created_at`; unique on `(date, time)`.
- `crm_tickets`: `id`, `idempotency_key` (unique), `session_id`, `event`,
  `summary`, `payload_json`, `source`, `created_at`.

The unique constraints are the last line of defense against duplicate bookings
and duplicate CRM tickets.

## 10. Voice conversation flow

The agent is instructed to:

1. Ask for missing information one question at a time.
2. Check availability before offering a slot.
3. Restate the name, date, and time.
4. Ask for explicit confirmation.
5. Only then call `book_reservation`.
6. Never claim success unless the tool returns success.

The stable voice pipeline is:

- LLM: `google/gemma-4-31b-it`
- STT: `assemblyai/universal-3-6-pro`
- TTS: `fishaudio/s2.1-pro`
- Noise cancellation: `QUAIL_VF_S`
- Preemptive TTS: `false`

## 11. Fallback, retries, and idempotency

Post-call delivery is best-effort:

1. Write the call artifact locally first.
2. POST to n8n with `X-Webhook-Secret` and `X-Idempotency-Key`.
3. Retry up to three times on connection or HTTP failure.
4. If n8n still fails, POST to FastAPI `/crm/tickets`.
5. FastAPI returns `created=false` for an existing idempotency key.

Verified behavior:

- n8n without a secret or with a wrong secret returns `403`.
- n8n with the correct secret accepts a valid payload and returns `200`.
- The same post-call payload replayed did not create a second ticket.
- With n8n unreachable, the agent logged three failed attempts, then fallback
  returned `201` and created a ticket with source `agent`.

## 12. Latency and performance

The project target is:

```text
STT + LLM TTFT + TTS TTFB < 500 ms
```

Recorded baseline from `docs/LATENCY_RESULTS.md`:

| Metric | Mean | Median | P95 |
| --- | ---: | ---: | ---: |
| End-to-end | 2072.2 ms | 1771.1 ms | 3608.3 ms |
| LLM TTFT | 428.0 ms | - | - |
| TTS TTFB | 509.4 ms | - | - |

The `<500 ms` target is not achieved. The LLM and TTS stages alone already
exceed it in the recorded data. The repository reports the measured values
rather than claiming the target was met.

## 13. Testing and verification

Backend and agent:

```bash
cd agent
uv run pytest -q
uv run ruff format --check
uv run ruff check
```

Verified result:

```text
41 passed in 2.39s
20 files already formatted
All checks passed!
```

Frontend:

```bash
cd frontend
npm run lint
npm run build
```

Verified result:

```text
Found 0 warnings and 0 errors.
vite build: success
```

The build reports a chunk-size warning for the main JavaScript bundle
(`833.00 kB`, `231.70 kB` gzip). This is a warning, not a build failure.

Manual voice verification:

```bash
cd agent
lk agent debugger start --audio
lk agent debugger say "Hi, I would like to book an appointment for June 15, 2027 at 10 AM."
lk agent debugger say "My name is Test Caller."
lk agent debugger say "Yes, that is correct. Please book it."
lk agent debugger stop --chat-history
```

Verified result:

- `check_slot_availability` returned available.
- `book_reservation` returned confirmed.
- SQLite reservation id `6`: `Test Caller`, `2027-06-15`, `10:00`.

Post-call verification:

- The debugger console session does not fire `on_session_end`.
- The real console session report was passed to the same
  `post_call.handle_session_end` handler.
- n8n returned `200`.
- One CRM ticket was created with source `n8n-reservation`.
- A replay returned `200` but did not create a duplicate.
- The real database now has two tickets total: the historical Nora ticket and
  the new Test Caller ticket. The new call produced exactly one.

## 14. Security notes

- `agent/.env.local` and `.env.n8n` must stay out of git.
- The n8n workflow checks `x-webhook-secret` against `N8N_WEBHOOK_SECRET`.
- FastAPI `/crm/tickets` also requires the shared secret.
- CORS is restricted by `ALLOWED_ORIGINS`.
- LiveKit tokens have a configurable TTL.
- The demo token endpoint does not authenticate end users.
- Rate limits are in memory and reset when the backend restarts.
- The n8n webhook secret is provided through `.env.n8n` and is not committed.
- Do not print secrets in logs, README files, screenshots, or commit messages.

## 15. Troubleshooting

### Port 8000 is already in use

Use `8001` for this project. `8000` may be occupied by another local service.

### n8n webhook returns 404

The workflow is not active or the webhook is not registered yet. Publish the
workflow, enable it, and wait a few seconds. Verify with:

```bash
docker exec project25-n8n n8n list:workflow --active=true
```

### n8n returns 403

The `x-webhook-secret` header does not match the n8n environment. Update
`N8N_WEBHOOK_SECRET` in `.env.n8n`, restart n8n, and use the same value in
`agent/.env.local`.

### n8n cannot reach FastAPI

Inside Docker, use the host bridge gateway (for example
`http://172.17.0.1:8001`, or `http://host.docker.internal:8001` on Docker
Desktop), not `http://127.0.0.1:8001`. Set `PROJECT25_BACKEND_URL` in the container.

### n8n Code node cannot read `$env`

Set `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` in the n8n container.

### `lk: command not found`

Install the LiveKit CLI or add `~/.local/bin` to `PATH`.

### npm fails on a UNC path inside WSL

Use a Linux Node installation, or run:

```bash
node node_modules/vite/bin/vite.js
```

### Post-call did not run after `lk agent debugger stop`

The debugger runs in console mode and does not emit the server's
`on_session_end` hook. Use a real LiveKit room/browser call to verify automatic
post-call delivery.

## 16. What is left

Completed in this pass:

- Signed cookie demo sign-in for `POST /token` (`DEMO_PASSPHRASE`,
  `SESSION_SECRET`, `SESSION_TTL_SECONDS`, `SESSION_COOKIE_SECURE`).
- Shared SQLite rate limiting across workers instead of in-memory counters.
- Generic CRM webhook adapter while SQLite remains the durable ticket store.
- Automated browser E2E for join, book, disconnect, reservation refresh, and
  sign-in gating, with a CI job.
- Frontend code splitting; the main chunk is about 225 kB and LiveKit is loaded
  in separate chunks.
- Production secret-management guidance and a manual audio checklist in
  `docs/SECURITY.md` and `docs/TESTING.md`.

Remaining:

- Verify automatic post-call delivery on a real LiveKit room disconnect with a
  browser participant. The handler and artifact path are covered by
  `agent/tests/test_post_call.py`; the debugger does not trigger the hook.
- Human-only audio checks: microphone quality, echo, barge-in, and
  interruption behavior (see `docs/TESTING.md`).
- Improve measured latency toward the `<500 ms` target; the current baseline
  remains above it.
- Add per-user accounts, authorization on reservation reads, and an audit log
  if the demo passphrase is not sufficient.
- For multi-host deployments, replace the SQLite rate-limit store with Redis or
  an API gateway and add encryption at rest.

## 17. FAQ

### 1. What does this project do?

It is a voice appointment reservation agent with a React dashboard, FastAPI
backend, SQLite persistence, and n8n post-call automation.

### 2. Which voice stack is used?

LiveKit Agents with streaming STT, an LLM, and streaming TTS over WebRTC.

### 3. How is a booking verified?

The agent calls `check_slot_availability`, reads the details back, asks for
explicit confirmation, then calls `book_reservation`.

### 4. Where is data stored?

In `agent/reservations.sqlite3` by default. Set `RESERVATIONS_DB_PATH` to
override it.

### 5. How do I start the backend?

Run `uv run uvicorn src.api:app --host 0.0.0.0 --port 8001` from `agent/`.

### 6. Why port 8001?

Port 8000 may already be used by another local service. The project defaults to
8001 to avoid collisions.

### 7. How do I change the backend URL?

Set `BACKEND_URL` for the agent, `VITE_BACKEND_URL` for the frontend, and
`PROJECT25_BACKEND_URL` for n8n.

### 8. How does the frontend reach the backend?

It calls relative `/api` routes and the Vite dev server proxies them to
`VITE_BACKEND_URL` (default `http://127.0.0.1:8001`).

### 9. How does n8n reach the backend?

Through `PROJECT25_BACKEND_URL`. The committed workflow falls back to
`http://172.17.0.1:8001`; set the variable to your Docker host gateway.

### 10. How is n8n authenticated?

The webhook checks `x-webhook-secret` against `N8N_WEBHOOK_SECRET`; both CRM
HTTP nodes send that same header.

### 11. What happens if n8n is down?

The agent retries three times, then posts the report directly to FastAPI
`/crm/tickets`.

### 12. How many retries are there?

Three attempts with short exponential backoff.

### 13. How are duplicates prevented?

`reservations` has a unique `(date, time)` constraint and `crm_tickets` has a
unique `idempotency_key`.

### 14. What is the idempotency key?

For post-call reports it is `session_id:job_id` when a job id exists, otherwise
the session id.

### 15. How do I import the n8n workflow?

Use `n8n import:workflow --input=/tmp/workflow.json` inside the n8n container.

### 16. How do I activate the workflow?

Publish it and enable it in the n8n UI. Verify with
`n8n list:workflow --active=true`.

### 17. Why does the webhook return 404?

The workflow is inactive or the webhook registration has not propagated yet.

### 17. How do I test the webhook?

POST to `http://127.0.0.1:5678/webhook/reservation-call` with
`x-webhook-secret` and a valid payload.

### 18. What does the post-call report contain?

Session metadata, transcript, tool calls, reservations, latency, usage, errors,
and non-secret agent configuration.

### 19. Does the debugger trigger post-call automatically?

No. It runs in console mode and does not emit the server's `on_session_end`
hook. The handler was verified separately with the real session report.

### 20. How was the real voice conversation tested?

With `lk agent debugger start --audio`, which speaks user turns through LiveKit
Inference TTS into the agent's full STT-LLM-TTS pipeline.

### 21. Was the booking saved to the real database?

Yes. Reservation id `6` is `Test Caller`, `2027-06-15`, `10:00`.

### 22. Was a CRM ticket created?

Yes. The post-call path created exactly one new ticket with source
`n8n-reservation`.

### 23. How many CRM tickets are in the database now?

Two: the historical Nora ticket and the new Test Caller ticket.

### 24. How do I run the tests?

Run `uv run pytest -q` from `agent/`.

### 25. How do I lint the frontend?

Run `npm run lint` from `frontend/`.

### 26. Did the frontend build pass?

Yes. `npm run build` succeeds and LiveKit is split into separate chunks.

### 27. What latency was measured?

Baseline end-to-end mean was `2072.2 ms`, median `1771.1 ms`, P95 `3608.3 ms`.

### 28. Is the `<500 ms` target achieved?

No. The recorded data does not meet the target, and the README does not claim it
does.

### 29. What is the most important remaining task?

Verify automatic post-call delivery on a real browser or LiveKit room
disconnect, then complete the manual audio checklist.

### 30. How do I run the browser E2E tests?

From `frontend/`, run `npm ci`, `npx playwright install --with-deps chromium`,
then `npm run test:e2e`. See `docs/TESTING.md` for the WSL workaround.

## Team

ISG Tunis - AI Engineering & Software Architecture

Academic Year: 2026-2027
