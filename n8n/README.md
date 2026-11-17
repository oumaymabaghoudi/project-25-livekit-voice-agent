# Post-call automation with n8n

The agent writes a call artifact locally, then sends the same payload to an n8n
webhook. If n8n is unavailable, the agent retries and falls back to the FastAPI
`POST /crm/tickets` endpoint so a call report is not lost.

## Import the workflow

1. Open n8n and choose **Workflows → Import from file**.
2. Select [`workflow.json`](workflow.json).
3. Create a **Header Auth** credential named `Project 25 Webhook Header Auth`
   with header name `x-webhook-secret` and the same value as
   `N8N_WEBHOOK_SECRET` in `agent/.env.local`. The committed workflow references
   this credential on the Webhook node and on both CRM HTTP Request nodes.
4. The workflow reads `PROJECT25_BACKEND_URL` (default
   `http://host.docker.internal:8001`) and POSTs to its `/crm/tickets` endpoint.
   Set that variable in the n8n container environment if the backend runs
   elsewhere. Keep `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` so the Code node can
   read it.
5. Publish/activate the workflow.

The importable workflow uses the path `/webhook/reservation-call`. If you
change it, update `N8N_WEBHOOK_URL` in the agent.

> The committed workflow has been validated end-to-end against the Project 25
> Docker n8n instance (n8n 2.47.5) and the FastAPI backend, including the
> reservation and follow-up branches and idempotent replays.

## Agent configuration

```bash
N8N_WEBHOOK_URL=https://your-n8n.example.com/webhook/reservation-call
N8N_WEBHOOK_SECRET=replace-with-a-long-random-value
BACKEND_URL=http://127.0.0.1:8001
```

`N8N_WEBHOOK_URL` is optional. When it is empty, the agent sends reports
directly to the backend CRM endpoint.

## n8n container configuration

```bash
PROJECT25_BACKEND_URL=http://host.docker.internal:8001
N8N_BLOCK_ENV_ACCESS_IN_NODE=false
```

`PROJECT25_BACKEND_URL` is read by the workflow's Code node and used by both
CRM HTTP Request nodes.

## Payload

The agent sends JSON shaped like [`sample_payload.json`](sample_payload.json).
The fields the workflow relies on are:

| Field | Meaning |
| --- | --- |
| `idempotency_key` | Stable key for retries and duplicate suppression. |
| `session_id` | LiveKit room name for the call. |
| `event` | Currently `call.completed`. |
| `summary` | Human-readable outcome, including a booking when one exists. |
| `reservations` | Reservations linked to this session. |
| `transcript` | Role and text for each call message. |
| `tool_calls` | Tool name, arguments, output, and error flag. |
| `latency` | Per-turn latency summary. |
| `agent_config` | Non-secret model and pipeline configuration. |

The `x-webhook-secret` header is sent when `N8N_WEBHOOK_SECRET` is configured.
The webhook uses the `Project 25 Webhook Header Auth` credential to validate it;
a missing or wrong header is rejected before the workflow executes.

## Test locally

Start the FastAPI backend and n8n, activate the workflow, then send the sample
payload:

```bash
curl -X POST http://localhost:5678/webhook/reservation-call \
  -H "Content-Type: application/json" \
  -H "x-webhook-secret: $N8N_WEBHOOK_SECRET" \
  --data @n8n/sample_payload.json
```

Expected response:

```json
{
  "ok": true,
  "idempotency_key": "reservation-demo:job-demo-001",
  "routed": "reservation"
}
```

## Failure behavior

- The agent writes `agent/post_call_artifacts/<session>.json` before delivery.
- n8n delivery is retried with exponential backoff.
- If n8n still fails, the agent posts to `/crm/tickets` with the same
  idempotency key.
- The backend stores the ticket once and returns `200` for duplicates.
