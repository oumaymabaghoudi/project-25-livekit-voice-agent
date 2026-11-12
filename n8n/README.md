# Post-call automation with n8n

The agent writes a call artifact locally, then sends the same payload to an n8n
webhook. If n8n is unavailable, the agent retries and falls back to the FastAPI
`POST /crm/tickets` endpoint so a call report is not lost.

## Import the workflow

1. Open n8n and choose **Workflows → Import from file**.
2. Select [`workflow.json`](workflow.json).
3. Set `N8N_WEBHOOK_SECRET` in the n8n environment. Use the same value in
   `agent/.env.local`.
4. Replace the two NoOp nodes with the CRM action you need:
   - **Append booking to CRM** for calls that ended with a reservation.
   - **Create follow-up task** for calls that did not book.
5. Activate the workflow.

The importable workflow uses the path `/webhook/reservation-call`. If you
change it, update `N8N_WEBHOOK_URL` in the agent.

> The committed workflow is a template. It has not been run against a live n8n
> instance in this repository. The two NoOp nodes are deliberate placeholders
> so the workflow imports without credentials.

## Agent configuration

```bash
N8N_WEBHOOK_URL=https://your-n8n.example.com/webhook/reservation-call
N8N_WEBHOOK_SECRET=replace-with-a-long-random-value
BACKEND_URL=http://127.0.0.1:8000
```

`N8N_WEBHOOK_URL` is optional. When it is empty, the agent sends reports
directly to the backend CRM endpoint.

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
The workflow compares it to its own `N8N_WEBHOOK_SECRET` environment variable.
If n8n blocks environment access in Code nodes, enable `$env` access or move the
check to a Header Auth credential on the Webhook node.

## Test locally

Start n8n, activate the workflow, then send the sample payload:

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
