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

## Automated browser E2E

`frontend/e2e/voice-studio.spec.ts` covers sign-in gating, room join, the
in-call console, End/disconnect, the reservation refresh, and the return to the
pre-call view. The API is mocked with Playwright routes, and LiveKit is replaced
with stubs through the `E2E=1` Vite alias in `frontend/vite.config.ts`, so the
test needs no LiveKit credentials or agent worker.

```bash
cd frontend
npm ci
npx playwright install --with-deps chromium
npm run test:e2e
```

On WSL without root access, install the browser dependencies into a local
directory and point `LD_LIBRARY_PATH` at it before running the tests:

```bash
mkdir -p /tmp/pwlibs && cd /tmp/pwlibs
apt-get download libnspr4 libnss3 libasound2t64
for f in *.deb; do dpkg-deb -x "$f" extracted; done
cd .../frontend
LD_LIBRARY_PATH=/tmp/pwlibs/extracted/usr/lib/x86_64-linux-gnu npm run test:e2e
```

The post-call path is covered separately by
`agent/tests/test_post_call.py::test_handle_session_end_delivers_ticket_and_writes_artifact`,
which drives the real session-end handler with a fake report and asserts the
artifact and CRM ticket.

## Manual end-to-end checklist

1. Start FastAPI, the agent worker, and the frontend. Set `DEMO_PASSPHRASE` and
   sign in when the gate is enabled.
2. Open the frontend with a real microphone and headphones; allow mic access.
3. Confirm the agent greets you and the live transcript matches what you said.
4. Ask for availability on a valid future date.
5. Book a slot, confirm the read-back, and verify the reservation appears in
   the table.
6. Try to book the same slot again; expect a conflict message.
7. Interrupt the agent while it is speaking; confirm it yields within one
   phrase and does not talk over you.
8. Move the microphone close to the speakers to induce echo; confirm noise
   cancellation stops the agent from transcribing itself.
9. Switch microphones in the in-call selector and confirm the level changes.
10. End the call and check `agent/post_call_artifacts/`, the CRM ticket count,
    and the n8n execution. Confirm the UI returns to the pre-call view.
11. Check `agent/latency_turns.csv` and run the analyzer.

Steps 1-6 and 10-11 are also exercised in automated form by the E2E and Python
tests above. Steps 7-9 need physical audio hardware and a human listener; they
cannot be verified by the automated suite.

## What is not covered

- No automated test sends a real n8n webhook or starts a real LiveKit room;
  delivery is tested at the payload/handler level and the UI with stubs.
- Audio quality, echo, and barge-in require the manual checklist above.
- The committed historical latency files predate the current recorder, so they
  do not include STT or end-of-turn measurements.
