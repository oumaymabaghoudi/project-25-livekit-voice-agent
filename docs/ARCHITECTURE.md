# Architecture

## System context

Project 25 is a real-time appointment reservation agent. A browser joins a
LiveKit room, the agent joins the same room, and the two exchange audio over
WebRTC. The agent uses streaming STT, an LLM, and streaming TTS. Reservation
writes go through a FastAPI backend so the voice model never owns database
state. When a call ends, a post-call report is written locally and delivered to
n8n, with a backend CRM endpoint as fallback.

```mermaid
flowchart LR
    Browser[React frontend] <-->|WebRTC audio| LiveKit[LiveKit SFU]
    LiveKit <-->|WebRTC audio| Agent[Python agent worker]
    Browser -->|GET /token| API[FastAPI backend]
    Agent -->|tool calls| API
    API --> DB[(SQLite)]
    Agent -->|post-call report| N8N[n8n webhook]
    Agent -.->|fallback| API
    N8N --> CRM[CRM / follow-up task]
```

## Components

| Component | Path | Responsibility |
| --- | --- | --- |
| React frontend | `frontend/` | Requests a token, joins the room, renders the agent state and transcript, shows reservations, ends the call. |
| FastAPI backend | `agent/src/api.py` | Issues LiveKit tokens, validates availability, creates reservations, stores CRM tickets, exposes health. |
| Voice agent | `agent/src/agent.py` | Runs the STT-LLM-TTS pipeline, calls reservation tools, handles barge-in and turn-taking. |
| Booking store | `agent/src/booking_store.py` | Owns SQLite schema, validation, reservations, and CRM ticket persistence. |
| Backend client | `agent/src/backend_client.py` | Async HTTP client used by the agent tools and post-call delivery. |
| Latency recorder | `agent/src/latency.py` | Writes per-turn latency rows and per-session summaries. |
| Post-call | `agent/src/post_call.py` | Builds the session report, writes an artifact, delivers to n8n or the backend. |
| Simulation support | `agent/src/simulation.py` | Seeds a deterministic in-memory calendar from scenario userdata and grades final state. |
| n8n workflow | `n8n/workflow.json` | Receives the post-call payload, branches on whether a booking exists, and acknowledges the webhook. |

## Call sequence

```mermaid
sequenceDiagram
    participant U as Caller
    participant F as React frontend
    participant A as FastAPI
    participant L as LiveKit
    participant G as Agent worker
    participant D as SQLite

    U->>F: Open page
    F->>A: POST /token
    A->>L: Create room + agent dispatch grant
    A-->>F: participant_token
    F->>L: Join room with token
    L->>G: Dispatch job
    G->>L: Join room, publish audio
    G->>U: Greeting
    U->>G: "Book June 15 at 10"
    G->>A: GET /availability
    A->>D: Check slot
    A-->>G: available
    G->>U: Read back name/date/time
    U->>G: "Yes"
    G->>A: POST /reservations
    A->>D: INSERT reservation
    A-->>G: confirmed
    G->>U: Confirmation
    U->>F: End call
    G->>G: Write latency + call artifact
    G->>A: POST /crm/tickets (fallback)
```

## Data model

`reservations` stores one row per booked slot. `(date, time)` is unique, so two
callers cannot book the same slot. `session_id` links a reservation to the
LiveKit room that created it. `created_at` is an ISO timestamp.

`crm_tickets` stores post-call reports. `idempotency_key` is unique, which makes
n8n retries and backend fallback safe: a duplicate delivery returns the existing
ticket instead of creating another one.

## Design decisions

- **The backend owns state.** The LLM can request a booking, but only the
  FastAPI endpoint writes the database. This keeps tool results auditable.
- **The agent never confirms without a tool result.** The system prompt and the
  tool descriptions both require an availability check and explicit caller
  confirmation before `book_reservation`.
- **Session identity comes from the room name.** Reservations and post-call
  reports are grouped by the LiveKit room, so a report can be traced to a call.
- **Post-call delivery is best-effort.** A failed webhook must not break the
  call. The artifact is written first, then n8n is retried, then the backend
  stores the ticket.
- **Simulations are deterministic.** Scenario userdata seeds an in-memory
  calendar and mocks only tool execution, not tool selection. Final reservation
  state is graded separately from the transcript judge.

## Failure modes

| Failure | Behavior |
| --- | --- |
| Backend unavailable during a tool call | The tool returns a clear failure message; the agent must not claim success. |
| Duplicate reservation | Backend returns `409`; the agent offers another time. |
| Invalid date/time/name | Backend returns `400` with a validation code; the agent asks again. |
| n8n unavailable | Retries, then posts to `/crm/tickets`. |
| SQLite unavailable | API returns `503`; health check fails. |
| Missing LiveKit credentials | `/token` returns `500`; the frontend shows an error. |
| Agent audio fragmented | `PREEMPTIVE_TTS` defaults to `false`; use the stable pipeline. |

## Local deployment

Three processes are enough for a demo:

1. FastAPI on `127.0.0.1:8000`.
2. Agent worker connected to LiveKit Cloud.
3. Vite dev server on `127.0.0.1:5173`, proxying `/api` to FastAPI.

See the root `README.md` for commands.
