# Presentation outline

## Slide 1 — Problem and goal

- Real-time voice assistant for appointment reservations.
- Must handle natural turns, interruptions, and backend actions.
- Target: natural conversation with a measured latency budget.

## Slide 2 — Architecture

Use the diagram from `docs/ARCHITECTURE.md`:

- React frontend over WebRTC.
- LiveKit as the media server.
- Python agent with streaming STT, LLM, and TTS.
- FastAPI and SQLite own reservation state.
- n8n handles post-call automation.

## Slide 3 — Conversation flow

1. Browser requests a scoped token.
2. Agent joins the room and greets the caller.
3. Agent collects name, date, and time.
4. Agent checks availability through the backend.
5. Agent reads back the details and asks for confirmation.
6. Only then does it create the reservation.
7. Post-call report goes to n8n or the CRM fallback.

## Slide 4 — Reliability decisions

- The model never writes the database directly.
- The agent cannot claim success without a tool result.
- Duplicate slots are rejected by a unique constraint.
- Invalid dates, times, and names are validated twice: Pydantic and the booking
  store.
- Post-call delivery is idempotent and has a fallback.

## Slide 5 — Latency

- Show the target: STT + LLM + TTS < 500 ms.
- Show `docs/LATENCY_RESULTS.md`.
- Be explicit that historical exports are missing STT and end-of-turn data.
- Show the new per-turn CSV columns and the analyzer charts.
- State the honest conclusion: functional, but above the target on the recorded
  runs.

## Slide 6 — Testing

- 41 backend/agent tests.
- Frontend typecheck, build, and lint.
- Deterministic text simulations for booking flows.
- Audio simulations for turn-taking and barge-in.
- Manual browser checklist for the full audio path.

## Slide 7 — Security and limitations

- Secrets stay in `.env.local`.
- Webhook secret and CORS.
- In-memory rate limits, not distributed.
- No production auth on the demo token endpoint.
- n8n workflow is a template, not a tested production integration.

## Slide 8 — Demo

1. Open the dashboard.
2. Start a call.
3. Ask for availability.
4. Book a slot and confirm the read-back.
5. Show the reservation in the table.
6. Try a duplicate slot.
7. End the call and show the artifact / n8n execution.
8. Show the latency CSV and chart.

## Q&A preparation

- Why not let the LLM write to the database? Auditability and consistency.
- Why two validation layers? The API protects all clients; the store protects
  direct callers and tests.
- Why is end-to-end latency higher than the model sum? Endpointing, network,
  and playback.
- What happens if n8n is down? Retries, then backend CRM fallback.
- What is not finished? Real audio benchmark on the final pipeline, live n8n
  integration, and production authentication.
