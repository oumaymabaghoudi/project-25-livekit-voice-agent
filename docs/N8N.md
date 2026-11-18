# Post-call automation with n8n

The agent produces a call report when a session ends. n8n receives that report,
branches on whether a reservation was created, and hands it to a CRM or
follow-up action. If n8n is unavailable, the agent falls back to the FastAPI CRM
ticket endpoint.

```text
LiveKit session ends
  -> post_call.handle_session_end
  -> SessionReport + transcript + tool calls + latency
  -> local artifact
  -> n8n webhook (retries)
  -> backend /crm/tickets (fallback)
```

## Files

- `n8n/workflow.json` — importable workflow.
- `n8n/sample_payload.json` — representative agent payload.
- `n8n/README.md` — import, configuration, and test steps.

## Setup

1. Import `n8n/workflow.json` into n8n.
2. Set `N8N_WEBHOOK_SECRET` in the n8n container environment and use the
   same value in `agent/.env.local`. The `Secret valid?` node compares the
   incoming `x-webhook-secret` header with `$env.N8N_WEBHOOK_SECRET`; both CRM
   HTTP Request nodes send the same header.
3. Set `PROJECT25_BACKEND_URL` in the n8n container environment (the
   workflow falls back to `http://172.17.0.1:8001`). The CRM nodes POST to its `/crm/tickets`
   endpoint. Keep `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` so the workflow can read
   both environment variables.
4. Publish/activate the workflow.
5. Set the agent's `N8N_WEBHOOK_URL` to the production webhook URL.

The workflow path is `reservation-call`. If you change it, update
`N8N_WEBHOOK_URL`.

## Payload and idempotency

The payload includes `idempotency_key`, `session_id`, `event`, `summary`,
`transcript`, `tool_calls`, `reservations`, `latency`, and `agent_config`. The
key is `${session_id}:${job_id}` when a job id exists, otherwise the session id.

The backend stores `crm_tickets.idempotency_key` as a unique column. A duplicate
delivery returns the existing ticket with `200` instead of creating a second
one. The n8n workflow should use the same key when writing to its CRM.

## Testing

Use the sample payload:

```bash
curl -X POST http://localhost:5678/webhook/reservation-call \
  -H "Content-Type: application/json" \
  -H "x-webhook-secret: $N8N_WEBHOOK_SECRET" \
  --data @n8n/sample_payload.json
```

The workflow has been validated end-to-end against the Project 25 Docker n8n
instance (n8n 2.48.4) and the FastAPI backend. Both branches were exercised:
reservation calls route through **Persist reservation CRM ticket**, follow-up
calls route through **Persist follow-up CRM ticket**, and replayed payloads
return the existing ticket without creating duplicates. A missing or wrong
`x-webhook-secret` is rejected before execution.

## Failure behavior

- Artifact write happens before network delivery.
- Webhook delivery retries with exponential backoff.
- If n8n still fails, the agent posts to `/crm/tickets`.
- A failed delivery is logged; it does not crash the agent after the call.
