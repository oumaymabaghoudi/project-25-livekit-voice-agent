# Latency

## Target

The project target is:

```text
TTFT_STT + TTFT_LLM + TTFB_TTS < 500 ms
```

This is a per-stage target for the model pipeline. It is not the same as
end-to-end latency, which also includes capture, network transport, turn
detection, and playback.

## Metrics

`agent/src/latency.py` records one row per assistant turn in
`agent/latency_turns.csv`:

| Column | Meaning |
| --- | --- |
| `session_id` | LiveKit room name. |
| `turn` | Turn number within the session. |
| `stt_transcription_ms` | STT final transcript latency. |
| `end_of_turn_ms` | Turn-detector delay. |
| `llm_ttft_ms` | LLM time to first token. |
| `tts_ttfb_ms` | TTS time to first byte. |
| `playback_latency_ms` | Playback start latency when available. |
| `pipeline_ms` | Sum of STT, LLM, and TTS stages. |
| `total_with_eou_ms` | Pipeline plus end-of-turn. |
| `e2e_ms` | End-to-end latency reported by the SDK. |
| `config_label` | Experiment label, for example `baseline-stable`. |

Per-session summaries are appended to `agent/latency_summaries.jsonl` with
mean, median, P95, min, and max for each metric. The recorder also logs a
summary every ten turns.

## How to collect a run

1. Keep one configuration change per run.
2. Set a label:

   ```bash
   AGENT_CONFIG_LABEL=baseline-stable
   ```

3. Run a real voice session from the frontend.
4. Stop the agent so the session closes and the summary is written.
5. Analyze the data:

   ```bash
   cd agent
   python scripts/analyze_latency.py
   ```

The analyzer uses only the Python standard library. It writes
`docs/LATENCY_RESULTS.md` and SVG charts under `docs/charts/`.

## Current results

The committed historical exports were recorded before the new recorder existed.
They contain `e2e_ms`, `llm_ttft_ms`, and `tts_ttfb_ms`, but not STT or
end-of-turn time. See [LATENCY_RESULTS.md](LATENCY_RESULTS.md) for the generated
tables and charts.

Observed means from those files:

| Dataset | E2E mean | LLM TTFT mean | TTS TTFB mean |
| --- | ---: | ---: | ---: |
| `latency_baseline.csv` | 2072.2 ms | 428.0 ms | 509.4 ms |
| `latency_fishaudio.csv` | 2078.2 ms | 415.7 ms | 498.7 ms |
| `latency_metrics.csv` | 1989.5 ms | 486.0 ms | 871.6 ms |
| `latency_previous_test.csv` | 2060.0 ms | 458.6 ms | 562.2 ms |
| `latency_before_endpointing.csv` | 2802.2 ms | 471.5 ms | 476.9 ms |

These numbers do not demonstrate the 500 ms per-stage target. LLM and TTS alone
often exceed it, and the exports are missing STT. The correct conclusion is that
the pipeline is functional but still above the target, and that the new
instrumentation is needed to measure the full breakdown.

## Interpreting the numbers

- End-to-end latency includes endpointing and playback, so it is much larger
  than the sum of the model stages.
- P95 matters more than the mean for perceived quality. A single 8-second turn
  ruins a demo even if the mean is two seconds.
- Do not compare runs with different models, voices, or `PREEMPTIVE_TTS`
  settings as if they were one experiment.
- Turn numbers are session-scoped in the new recorder. Older files may contain
  several sessions appended together with turn numbers starting at 1 again.

## Optimization order

1. Measure the full STT + end-of-turn + LLM + TTS breakdown with the new
   recorder.
2. Reduce LLM time to first token: shorter prompt, smaller model, fewer tools.
3. Reduce TTS time to first byte: voice/model choice, disable expressive mode
   only if the quality trade-off is acceptable.
4. Reduce end-of-turn delay: tune the turn detector, not the LLM.
5. Re-test with the same scenarios and the same hardware.
6. Never enable `PREEMPTIVE_TTS` without listening for choppy audio.

## Limitations

- Browser and network conditions affect the measurement.
- The SDK's `e2e_ms` is not a substitute for a caller-side measurement.
- Audio simulations report caller-perceived latency separately; use them for a
  more realistic number before a release.
