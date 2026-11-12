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

- `n8n/workflow.json` — importable template.
- `n8n/sample_payload.json` — representative agent payload.
- `n8n/README.md` — import, configuration, and test steps.

## Setup

1. Import `n8n/workflow.json` into n8n.
2. Set `N8N_WEBHOOK_SECRET` in n8n and in `agent/.env.local`.
3. Replace the two NoOp nodes with real CRM actions.
4. Activate the workflow.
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

The template has not been executed against a live n8n instance in this
repository. The NoOp placeholders exist so the workflow imports without
credentials; replace them before claiming end-to-end automation.

## Failure behavior

- Artifact write happens before network delivery.
- Webhook delivery retries with exponential backoff.
- If n8n still fails, the agent posts to `/crm/tickets`.
- A failed delivery is logged; it does not crash the agent after the call.
