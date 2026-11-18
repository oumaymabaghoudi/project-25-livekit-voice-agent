# Latency results

Generated on 2026-11-11 21:31 UTC from the raw CSV files listed below. No values are synthetic.

## Summary

| Dataset | Rows | Sessions | E2E mean | E2E median | E2E P95 | LLM TTFT mean | TTS TTFB mean |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `latency_baseline.csv` | 17 | 1 | 2072.2 | 1771.1 | 3608.3 | 428.0 | 509.4 |
| `latency_before_endpointing.csv` | 13 | 1 | 2802.2 | 2009.1 | 8676.3 | 471.5 | 476.9 |
| `latency_fishaudio.csv` | 9 | 1 | 2078.2 | 2067.9 | 2636.6 | 415.7 | 498.7 |
| `latency_metrics.csv` | 3 | 1 | 1989.5 | 2041.6 | 2149.4 | 486.0 | 871.6 |
| `latency_previous_test.csv` | 6 | 1 | 2060.0 | 1866.0 | 2907.0 | 458.6 | 562.2 |

All values are milliseconds. End-to-end latency includes endpointing, network transport, and playback, so it is larger than the sum of the model stages.

## Charts

- [E2E — latency_baseline](charts/e2e-latency-baseline.svg)
- [E2E — latency_before_endpointing](charts/e2e-latency-before-endpointing.svg)
- [E2E — latency_fishaudio](charts/e2e-latency-fishaudio.svg)
- [E2E — latency_metrics](charts/e2e-latency-metrics.svg)
- [E2E — latency_previous_test](charts/e2e-latency-previous-test.svg)
- [Mean E2E by dataset](charts/e2e-means.svg)

## Per-dataset detail

### `latency_baseline.csv`

Label: `latency_baseline` · rows: 17 · sessions: 1 · missing E2E: 0 · duplicate turn keys: 3

| Metric | Count | Mean | Median | P95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM TTFT | 17 | 428.0 | 392.9 | 799.0 | 276.8 | 799.0 |
| TTS TTFB | 17 | 509.4 | 503.1 | 598.1 | 455.7 | 598.1 |
| End-to-end | 17 | 2072.2 | 1771.1 | 3608.3 | 1429.1 | 3608.3 |

### `latency_before_endpointing.csv`

Label: `latency_before_endpointing` · rows: 13 · sessions: 1 · missing E2E: 0 · duplicate turn keys: 3

| Metric | Count | Mean | Median | P95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM TTFT | 13 | 471.5 | 319.4 | 2295.6 | 184.1 | 2295.6 |
| TTS TTFB | 13 | 476.9 | 404.9 | 2548.3 | 127.2 | 2548.3 |
| End-to-end | 13 | 2802.2 | 2009.1 | 8676.3 | 882.0 | 8676.3 |

### `latency_fishaudio.csv`

Label: `latency_fishaudio` · rows: 9 · sessions: 1 · missing E2E: 0 · duplicate turn keys: 0

| Metric | Count | Mean | Median | P95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM TTFT | 9 | 415.7 | 424.1 | 539.8 | 261.1 | 539.8 |
| TTS TTFB | 9 | 498.7 | 500.5 | 512.3 | 481.4 | 512.3 |
| End-to-end | 9 | 2078.2 | 2067.9 | 2636.6 | 1601.9 | 2636.6 |

### `latency_metrics.csv`

Label: `latency_metrics` · rows: 3 · sessions: 1 · missing E2E: 0 · duplicate turn keys: 0

| Metric | Count | Mean | Median | P95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM TTFT | 3 | 486.0 | 453.3 | 627.5 | 377.2 | 627.5 |
| TTS TTFB | 3 | 871.6 | 881.4 | 1006.4 | 727.0 | 1006.4 |
| End-to-end | 3 | 1989.5 | 2041.6 | 2149.4 | 1777.4 | 2149.4 |

### `latency_previous_test.csv`

Label: `latency_previous_test` · rows: 6 · sessions: 1 · missing E2E: 0 · duplicate turn keys: 1

| Metric | Count | Mean | Median | P95 | Min | Max |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| LLM TTFT | 6 | 458.6 | 394.0 | 978.8 | 192.9 | 978.8 |
| TTS TTFB | 6 | 562.2 | 503.2 | 815.4 | 367.5 | 815.4 |
| End-to-end | 6 | 2060.0 | 1866.0 | 2907.0 | 1571.5 | 2907.0 |

## Interpretation

- The target is `TTFT_STT + TTFT_LLM + TTFB_TTS < 500 ms`.
- Older exports only contain `e2e_ms`, `llm_ttft_ms`, and `tts_ttfb_ms`; they cannot prove the per-stage target because STT and end-of-turn time were not recorded.
- New runs write `latency_turns.csv` with STT, end-of-turn, LLM, TTS, pipeline, and end-to-end columns plus a session id.
- Files with reset turn numbers (for example several sessions appended to one file) are reported as data-quality warnings, not as a single continuous run.
- Do not compare datasets recorded with different pipeline settings as if they were the same experiment.

## Reproduce

```bash
cd agent
python scripts/analyze_latency.py
```

The script reads `latency_*.csv` and writes this report plus SVG charts. It uses only the Python standard library.
