# Security

## Secrets

Secrets live in `agent/.env.local`, which is ignored by git. Never commit it or
paste its contents into logs, issues, or screenshots.

Required secrets:

- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`
- `LIVEKIT_URL`

Optional secret:

- `N8N_WEBHOOK_SECRET` — shared between the agent, n8n, and the backend CRM
  endpoint.

`agent/.env.example` documents variable names and safe defaults only.

## Token issuance

`POST /token` creates a scoped LiveKit token with room-join, publish, and
subscribe grants. The token also dispatches the `agent` worker to the room.

Current limitations:

- The token endpoint is public. Add authentication or a signed session before
  exposing it outside a demo.
- Tokens expire after `TOKEN_TTL_SECONDS` (default one hour).
- The endpoint is rate-limited per client IP, but the limiter is in memory and
  resets on restart.

## Webhook authentication

When `N8N_WEBHOOK_SECRET` is set:

- the agent sends `x-webhook-secret` on n8n and CRM requests;
- the backend rejects missing or wrong values with `401`;
- the n8n workflow compares the header with its own environment variable.

Use a long random value. The backend uses `secrets.compare_digest` to avoid
timing leaks.

If the secret is empty, the CRM endpoint is open. That is acceptable only for a
local demo.

## Input validation

- Pydantic validates request shapes and field lengths.
- `booking_store` validates date format, time format, offered slots, past dates,
  and name length.
- SQL statements use parameters, not string interpolation.
- Validation errors return `400`; database errors return `503` without exposing
  the SQL error to the client.

## CORS

Allowed origins come from `ALLOWED_ORIGINS`. The default is the local Vite dev
server. Do not use `*` with credentials in production.

## Rate limiting

The API limits token, booking, and CRM routes with an in-memory sliding window.
This protects a single-process demo from accidental loops. It is not a
distributed rate limiter; use Redis or an API gateway for multi-worker
deployments.

## Personal data

Call transcripts and reservations can contain personal data. The post-call
artifact under `agent/post_call_artifacts/` is written to local disk. Treat it as
sensitive:

- do not commit it;
- restrict access to the machine;
- define a retention period before production use;
- avoid sending transcripts to third parties without consent.

The agent logs configuration and session identifiers, not API keys or full
transcripts.

## n8n

- Keep the webhook behind HTTPS in production.
- Set `N8N_WEBHOOK_SECRET` and, if possible, restrict the webhook by IP or
  network policy.
- The committed workflow is a template; review any CRM node before activating it.
- n8n retries are idempotent because the payload carries an
  `idempotency_key`.

## Known gaps

- No user accounts or authorization on reservation reads.
- No CSRF protection because the frontend uses JSON requests to a same-origin
  proxy; revisit if cookies are added.
- No encryption at rest for SQLite.
- No secret rotation procedure.
- No audit log beyond application logs and CRM tickets.
