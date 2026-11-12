# Demo checklist

## Before the demo

- [ ] `agent/.env.local` has `LIVEKIT_URL`, `LIVEKIT_API_KEY`, and
      `LIVEKIT_API_SECRET`.
- [ ] FastAPI is running on `127.0.0.1:8000`.
- [ ] The agent worker is connected to LiveKit Cloud.
- [ ] The frontend is running on `127.0.0.1:5173`.
- [ ] `curl http://127.0.0.1:8000/health` returns `status: ok`.
- [ ] The browser has microphone permission.
- [ ] Headphones are connected.
- [ ] `PREEMPTIVE_TTS` is `false`.
- [ ] A known free slot exists in the database.
- [ ] n8n is running and the workflow is active, or the fallback is understood.
- [ ] `agent/post_call_artifacts/` is writable.
- [ ] `docs/LATENCY_RESULTS.md` is open in a second tab.

## Demo script

1. Open the dashboard and point out the reservation table and voice panel.
2. Start a call. Confirm the agent greets you.
3. Ask: "What times are available on June 15, 2027?"
4. Ask to book 10:00 as Jordan Reyes.
5. Confirm the read-back when asked.
6. Show the new row in the reservation table.
7. Try to book the same slot again. Show the conflict.
8. Interrupt the agent once while it is speaking.
9. End the call.
10. Show the post-call artifact and the n8n execution.
11. Show `agent/latency_turns.csv` and the chart.

## Fallbacks

- If audio fails, show the text simulation or the API with `curl`.
- If n8n is unavailable, show the backend CRM ticket fallback.
- If the network is slow, explain the latency stages and show the recorded data.
- If the frontend build is stale, run the dev server again.

## After the demo

- [ ] Stop the agent, API, frontend, and n8n.
- [ ] Check that no secret appears in logs or screenshots.
- [ ] Save the call artifact if it is needed for the report.
- [ ] Record which scenarios passed and which failed.
- [ ] Do not commit `.env.local`, the SQLite database, or artifacts.
