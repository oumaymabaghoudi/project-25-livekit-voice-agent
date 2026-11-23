# API reference

Base URL in local development: `http://127.0.0.1:8001`. The frontend calls the
same routes through `/api` and Vite proxies them. Set `BACKEND_URL` (agent) and
`VITE_BACKEND_URL` (frontend) when using a different host or port.

Interactive docs are available at `/docs` when the backend is running.

## `GET /`

Returns a small service banner.

```json
{
  "message": "Project 25 API is running",
  "version": "2.0.0",
  "docs": "/docs"
}
```

## `GET /health`

Checks that the API and SQLite database are reachable.

```json
{
  "status": "ok",
  "database": "ok",
  "timezone": "Africa/Tunis",
  "version": "2.0.0"
}
```

Returns `503` if the database cannot be opened.

## `GET /availability?date=YYYY-MM-DD&time=HH:MM`

Checks one slot. Invalid dates, invalid times, past dates, and unoffered times
return `400`.

```json
{
  "result": "2027-06-15 at 10:00 is available.",
  "available": true,
  "valid": true,
  "code": "available"
}
```

## `GET /reservations?session_id=...`

Lists reservations. `session_id` is optional; when present, only reservations
created by that LiveKit room are returned.

```json
[
  {
    "id": 1,
    "name": "Jordan Reyes",
    "date": "2027-06-15",
    "time": "10:00",
    "session_id": "reservation-demo",
    "created_at": "2026-11-11T10:00:40+00:00"
  }
]
```

## `POST /reservations`

Creates a reservation after the agent has checked availability and received
explicit confirmation.

Request:

```json
{
  "name": "Jordan Reyes",
  "date": "2027-06-15",
  "time": "10:00",
  "session_id": "reservation-demo"
}
```

Success: `201`

```json
{
  "message": "Reservation confirmed for Jordan Reyes on 2027-06-15 at 10:00.",
  "reservation": {
    "id": 1,
    "name": "Jordan Reyes",
    "date": "2027-06-15",
    "time": "10:00",
    "session_id": "reservation-demo",
    "created_at": "2026-11-11T10:00:40+00:00"
  }
}
```

Errors:

| Status | Meaning |
| --- | --- |
| `400` | Invalid name, date, time, past date, or unoffered slot. |
| `409` | The slot is already booked. |
| `429` | Booking rate limit exceeded. |
| `500` | Unexpected persistence error. |

Example:

```bash
curl -X POST http://127.0.0.1:8001/reservations \
  -H "Content-Type: application/json" \
  -d '{"name":"Jordan Reyes","date":"2027-06-15","time":"10:00","session_id":"demo"}'
```

## `POST /crm/tickets`

Stores a post-call report. Used as the fallback when n8n is unavailable. When
`N8N_WEBHOOK_SECRET` is configured, the request must include
`x-webhook-secret`.

Request:

```json
{
  "idempotency_key": "reservation-demo:job-demo-001",
  "session_id": "reservation-demo",
  "event": "call.completed",
  "summary": "Call ended with a confirmed reservation.",
  "payload": {},
  "source": "agent"
}
```

Responses:

- `201` when the ticket is new.
- `200` when the idempotency key already exists.
- `401` when the webhook secret is missing or wrong.

```json
{
  "created": true,
  "ticket": {
    "id": 1,
    "idempotency_key": "reservation-demo:job-demo-001",
    "session_id": "reservation-demo"
  }
}
```

## `GET /crm/tickets?limit=50`

Lists recent CRM tickets. `limit` must be between `1` and `500`. Requires
`x-webhook-secret` when configured.

## `GET /session`

Returns `{"auth_required": bool, "authenticated": bool}`. When
`DEMO_PASSPHRASE` is unset, `authenticated` is always `true`.

## `POST /session`

Accepts `{"passphrase": "..."}` and sets an `HttpOnly`, `SameSite=Strict` signed
cookie. Returns `{"ok": true, "expires_in": seconds}`.

Errors: `401` for a wrong passphrase, `503` when `DEMO_PASSPHRASE` is unset,
`429` when the token rate limit is exceeded.

## `POST /logout`

Clears the session cookie. Returns `{"ok": true}`.

## `POST /token`

Creates a LiveKit room name, participant identity, and access token. The token
includes a room-agent dispatch for the `agent` worker. Requires a valid session
cookie when `DEMO_PASSPHRASE` is set.

Response: `201`

```json
{
  "server_url": "wss://your-project.livekit.cloud",
  "participant_token": "eyJ...",
  "room_name": "reservation-abc123",
  "participant_identity": "user-def456"
}
```

Errors:

- `500` when `LIVEKIT_API_KEY`, `LIVEKIT_API_SECRET`, or `LIVEKIT_URL` is
  missing.
- `401` when a session cookie is required but missing or expired.
- `429` when the token rate limit is exceeded.

## Validation codes

Reservation validation can return these codes in the backend result:
`name_required`, `name_too_long`, `invalid_date`, `invalid_time`, `not_offered`,
and `past`.

## Rate limits

The API uses sliding windows stored in SQLite at `RATE_LIMIT_DB_PATH`:

| Route group | Limit |
| --- | --- |
| `/token`, `/session` | 60 requests per minute per client IP. |
| `/reservations` | 120 requests per minute per client IP. |
| `/crm/tickets` | 120 requests per minute per client IP. |

Counters are shared by all workers on the same host and survive restarts. Use
Redis or an API gateway for multi-host deployments. Configure with
`TOKEN_RATE_LIMIT`, `BOOKING_RATE_LIMIT`, `CRM_RATE_LIMIT`, and
`RATE_LIMIT_WINDOW_SECONDS`.
