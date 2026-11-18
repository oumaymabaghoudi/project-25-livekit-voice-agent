# Testing

## Backend and agent tests

From `agent/`:

```bash
uv run pytest -q
```

Current result: **41 passed**. The suite covers:

- reservation validation, duplicate slots, session links, schema migration;
- CRM ticket idempotency;
- API status codes, CORS, token creation, webhook secret handling;
- latency CSV rows and session summaries;
- post-call payload and transcript/tool extraction;
- simulation calendar, alternatives, past dates, and expected final state;
- configuration defaults.

Run formatting and lint checks:

```bash
uv run ruff format --check src tests scripts
uv run ruff check src tests scripts
```

## Frontend checks

From `frontend/`:

```bash
npm run lint
npm run build
```

`npm run build` runs `tsc -b` and `vite build`.

If `npm` resolves to a Windows install inside WSL and fails on the UNC path, use
the local Node binaries directly:

```bash
node node_modules/typescript/bin/tsc -b
node node_modules/vite/bin/vite.js build
node node_modules/oxlint/bin/oxlint
```

The current build succeeds. Vite warns that the main JS chunk is larger than
500 kB; that is a warning, not a failure.

## CI

`.github/workflows/ci.yml` runs the backend tests, Ruff checks, frontend lint,
and frontend build on pushes to `main` and `feature/voice-agent` and on pull
requests to `main`. It does not run simulations, so it needs no LiveKit
credentials and spends no inference credits.

## Scenario simulations

Text simulations test the LLM, tools, and conversation logic without audio:

```bash
cd agent
AGENT_TODAY=2026-11-11 lk agent simulate text --scenarios scenarios.yaml
```

Audio simulations test STT, TTS, turn-taking, and barge-in:

```bash
AGENT_TODAY=2026-11-11 lk agent simulate audio --scenarios scenarios.yaml
```

Degraded audio:

```bash
AGENT_TODAY=2026-11-11 lk agent simulate audio \
  --scenarios scenarios.yaml \
  --background-noise \
  --low-quality-microphone
```

The scenarios seed a deterministic calendar and grade the final reservation
state. They do not call the real backend during a simulation.

Simulations use LiveKit Cloud inference and may cost money. Run a few scenarios
while iterating, and a larger sampled pass before a release.

## Agent debugger

For a turn-by-turn check without a full call:

```bash
cd agent
lk agent debugger start
lk agent debugger say "Hi, I'd like to book an appointment."
lk agent debugger say "Jordan Reyes, June 15 2027 at 10 AM."
lk agent debugger stop
```

Restart the debugger after code edits. A running session keeps the old code.

## Manual end-to-end checklist

1. Start FastAPI, the agent worker, and the frontend.
2. Open the frontend and allow microphone access.
3. Confirm the agent greets you.
4. Ask for availability on a valid future date.
5. Book a slot, confirm the read-back, and verify the reservation appears in
   the table.
6. Try to book the same slot again; expect a conflict message.
7. Interrupt the agent while it is speaking; confirm it yields.
8. End the call and check `agent/post_call_artifacts/` and the n8n execution.
9. Check `agent/latency_turns.csv` and run the analyzer.

## What is not covered

- No browser E2E test framework is configured.
- No automated test sends a real n8n webhook; delivery is tested at the payload
  level only.
- Audio quality and barge-in require an audio simulation or a real call.
- The committed historical latency files predate the current recorder, so they
  do not include STT or end-of-turn measurements.
