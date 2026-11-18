# Post-call automation with n8n (Docker)

The agent sends a call report to the n8n webhook `/webhook/reservation-call`.
n8n checks the secret, routes on whether a reservation exists, and posts a CRM
ticket to the FastAPI backend (`POST /crm/tickets`). If n8n fails, the agent
falls back to the backend endpoint directly.

```text
agent -> n8n webhook -> Secret valid? -> Validate and normalize
      -> Has reservation? -> Persist ... CRM ticket -> Acknowledge webhook
                 wrong secret -> Reject invalid secret (HTTP 403)
```

## Files

- `workflow.json` — importable workflow (no n8n credentials needed).
- `sample_payload.json` — representative agent payload.

## Setup

1. n8n: **Import from file** -> `workflow.json`, then **Save** and **Publish**.
   Ensure `N8N_BLOCK_ENV_ACCESS_IN_NODE=false` so the workflow can read `$env`.
2. Backend (from `agent/`): `uv run uvicorn src.api:app --host 0.0.0.0 --port 8001`.
3. Set `N8N_WEBHOOK_SECRET` in the n8n container environment and use the
   same value in `agent/.env.local`. The workflow reads it with `$env`.
4. Set `PROJECT25_BACKEND_URL` to the backend URL reachable from the n8n
   container (default `http://172.17.0.1:8001`, the Docker bridge gateway).
   Check yours with:
   `docker inspect <n8n_container> --format '{{range .NetworkSettings.Networks}}{{.Gateway}}{{end}}'`.
   If the backend is unreachable, allow port 8001 for the Docker zone, e.g.
   `sudo firewall-cmd --zone=docker --add-port=8001/tcp`.

Check from the container (should print the health JSON):
`docker exec <n8n_container> wget -qO- http://172.17.0.1:8001/health`

## Changing the secret

Update `N8N_WEBHOOK_SECRET` in the n8n container environment, restart n8n, and
use the same value in `agent/.env.local`.

## Test

```bash
curl -i -X POST http://localhost:5678/webhook/reservation-call -H "Content-Type: application/json" -H "x-webhook-secret: $N8N_WEBHOOK_SECRET" --data @n8n/sample_payload.json
```

Expected: `200`. Replaying the same payload returns the same ticket (idempotency
key), no duplicate. A wrong secret returns `403`.

## Security

The workflow reads the webhook secret from `N8N_WEBHOOK_SECRET`; no secret is
committed to the repository. Use a strong random value for any real deployment.
