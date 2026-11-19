# Security

## Secrets

For local development, secrets live in `agent/.env.local` and `.env.n8n`, which
are ignored by git. Never commit them or paste their contents into logs, issues,
or screenshots.

Required secrets:

- `LIVEKIT_API_KEY`
- `LIVEKIT_API_SECRET`
- `LIVEKIT_URL`

Optional secrets:

- `N8N_WEBHOOK_SECRET` — shared between the agent, n8n, and the backend CRM
  endpoint.
- `CRM_WEBHOOK_SECRET` — shared with an external CRM webhook when configured.
- `DEMO_PASSPHRASE` — enables the demo sign-in gate on `POST /token`.
- `SESSION_SECRET` — signs session cookies; set a stable shared value in
  production or sessions invalidate on restart.

`agent/.env.example` documents variable names and safe defaults only.

Production secret management:

- Inject these values as environment variables from a managed secret store
  (AWS Secrets Manager, GCP Secret Manager, Azure Key Vault, HashiCorp Vault, or
  GitHub Environment secrets). Do not ship `.env.local` to production.
- Give each environment its own values and rotate `N8N_WEBHOOK_SECRET`,
  `CRM_WEBHOOK_SECRET`, `SESSION_SECRET`, and LiveKit keys on a schedule.
- Rotation is zero-downtime for webhooks when both the agent and n8n/CRM read the
  secret from the environment at request time; restart workers after rotation.
- Set `SESSION_COOKIE_SECURE=true` and serve the API over HTTPS in production.

## Token issuance

`POST /token` creates a scoped LiveKit token with room-join, publish, and
subscribe grants. The token also dispatches the `agent` worker to the room.

Authentication:

- When `DEMO_PASSPHRASE` is set, `POST /session` accepts the passphrase and sets
  an `HttpOnly`, `SameSite=Strict` signed cookie. `POST /token` requires that
  cookie; `GET /session` reports the current state and `POST /logout` clears it.
- The cookie is HMAC-signed and expires after `SESSION_TTL_SECONDS`. Several
  workers can verify it when they share `SESSION_SECRET`.
- If `DEMO_PASSPHRASE` is unset, the token endpoint stays public for the local
  demo. Configure it before exposing the API.
- Tokens expire after `TOKEN_TTL_SECONDS` (default one hour).
- Session creation and token issuance are rate-limited per client IP.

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

Token, booking, and CRM routes use a sliding window stored in
`RATE_LIMIT_DB_PATH` (SQLite, WAL mode). All backend workers sharing that file
see the same counters, so the limit survives restarts and applies across
processes on one host. For multiple hosts, use Redis or an API gateway instead.

Limits are configurable with `TOKEN_RATE_LIMIT`, `BOOKING_RATE_LIMIT`,
`CRM_RATE_LIMIT`, and `RATE_LIMIT_WINDOW_SECONDS`.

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

- The demo passphrase is a shared gate, not per-user accounts; reservation reads
  are still unauthenticated.
- CSRF risk is limited by `SameSite=Strict` cookies and JSON requests, but an
  origin check or CSRF token is advisable for a production login.
- No encryption at rest for SQLite.
- No audit log beyond application logs and CRM tickets.
