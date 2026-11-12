# Project 25 — Real-Time Low-Latency Voice & Multimodal Agent Architecture

A real-time appointment reservation assistant built with WebRTC, LiveKit,
Python, FastAPI, SQLite, React, and n8n.

The agent holds a natural voice conversation, checks availability through a
backend API, confirms the details with the caller, and only then creates the
reservation. When the call ends, it writes a report and sends it to n8n for
post-call automation.

## Features

- Streaming STT, LLM, and TTS over LiveKit.
- Turn detection and barge-in handling.
- Noise cancellation with `ai_coustics`.
- Availability checks and reservation creation through FastAPI.
- Duplicate-slot protection and input validation.
- Session-linked reservations and CRM tickets.
- Per-turn latency CSV and per-session summaries.
- Post-call delivery to n8n with backend fallback.
- React dashboard with live transcript, agent state, and reservations.
- Deterministic simulation scenarios for booking flows.
- 41 backend and agent tests.

## Architecture

```mermaid
flowchart LR
    Browser[React frontend] <-->|WebRTC audio| LiveKit[LiveKit SFU]
    LiveKit <-->|WebRTC audio| Agent[Python agent]
    Browser -->|GET /token| API[FastAPI]
    Agent -->|tools| API
    API --> DB[(SQLite)]
    Agent -->|post-call report| N8N[n8n]
    Agent -.->|fallback| API
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for the full component and
sequence diagrams.

## Repository layout

```text
agent/                 Python agent, FastAPI backend, tests, scenarios
  src/agent.py         LiveKit voice agent entrypoint
  src/api.py           FastAPI app
  src/booking_store.py SQLite persistence and validation
  src/backend_client.py Async HTTP client with retries
  src/latency.py       Per-turn latency recorder
  src/post_call.py     Session report and n8n/backend delivery
  src/simulation.py    Deterministic simulation state
  tests/               pytest suite
  scripts/analyze_latency.py
frontend/              React + Vite dashboard
n8n/                   Importable workflow and sample payload
docs/                  Architecture, API, latency, testing, security, demo
```

## Quick start

### 1. Backend

```bash
cd agent
uv sync --dev
cp .env.example .env.local
# Fill in LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET.
uv run uvicorn src.api:app --reload
```

Check it:

```bash
curl http://127.0.0.1:8000/health
```

### 2. Agent worker

In another terminal:

```bash
cd agent
uv run python src/agent.py dev
```

Or use the LiveKit CLI:

```bash
lk agent dev
```

### 3. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://127.0.0.1:5173`. The Vite dev server proxies `/api` to
`http://127.0.0.1:8000`.

If `npm` resolves to a Windows install inside WSL and fails on the UNC path, use
the local binaries directly:

```bash
node node_modules/vite/bin/vite.js
```

## Configuration

Copy `agent/.env.example` to `agent/.env.local`. The important variables are:

| Variable | Purpose |
| --- | --- |
| `LIVEKIT_URL` | LiveKit Cloud or self-hosted URL. |
| `LIVEKIT_API_KEY` | LiveKit API key. |
| `LIVEKIT_API_SECRET` | LiveKit API secret. |
| `BACKEND_URL` | FastAPI base URL used by agent tools. |
| `RESERVATIONS_DB_PATH` | Optional SQLite path. |
| `N8N_WEBHOOK_URL` | Optional n8n webhook. |
| `N8N_WEBHOOK_SECRET` | Shared webhook secret. |
| `ALLOWED_ORIGINS` | Comma-separated CORS origins. |
| `PREEMPTIVE_TTS` | Keep `false` for stable audio. |
| `AGENT_CONFIG_LABEL` | Label for latency runs. |
| `AGENT_TODAY` | Pins the agent date for simulations. |

Secrets belong only in `.env.local`, which is ignored by git.

## Testing

Backend and agent:

```bash
cd agent
uv run pytest -q
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
```

Frontend:

```bash
cd frontend
npm run lint
npm run build
```

Simulations:

```bash
cd agent
AGENT_TODAY=2026-11-11 lk agent simulate text --scenarios scenarios.yaml
```

Audio simulations and degraded-audio flags are documented in
[docs/TESTING.md](docs/TESTING.md).

## Latency

The target is:

```text
TTFT_STT + TTFT_LLM + TTFB_TTS < 500 ms
```

The agent writes `agent/latency_turns.csv` and
`agent/latency_summaries.jsonl`. Analyze the data with:

```bash
cd agent
python scripts/analyze_latency.py
```

This writes [docs/LATENCY_RESULTS.md](docs/LATENCY_RESULTS.md) and SVG charts.
The committed historical exports predate the current recorder and do not include
STT or end-of-turn time, so they do not prove the target. See
[docs/LATENCY.md](docs/LATENCY.md) for the honest interpretation.

## Documentation

- [Architecture](docs/ARCHITECTURE.md)
- [WebRTC and voice path](docs/WEBRTC.md)
- [API reference](docs/API.md)
- [Latency](docs/LATENCY.md)
- [Latency results](docs/LATENCY_RESULTS.md)
- [Testing](docs/TESTING.md)
- [Security](docs/SECURITY.md)
- [n8n automation](docs/N8N.md)
- [Presentation outline](docs/PRESENTATION.md)
- [Demo checklist](docs/DEMO_CHECKLIST.md)

## Known limitations

- The demo token endpoint has no user authentication.
- Rate limits are in memory and reset on restart.
- The n8n workflow is an importable template with placeholder CRM nodes; it has
  not been run against a live n8n instance in this repository.
- Real audio quality, barge-in, and caller-perceived latency require an audio
  simulation or a real browser call.
- Historical latency exports are incomplete and are reported as such.

## Team

ISG Tunis — AI Engineering & Software Architecture

Academic Year: 2026–2027

Group members: to be added.
