#!/usr/bin/env python3
"""Summarize latency CSV exports and render dependency-free SVG charts.

This script only reads the CSV files it is given. It never invents values and
never overwrites the raw measurements. Run it from the repository root or the
agent directory:

    python agent/scripts/analyze_latency.py
    python scripts/analyze_latency.py --glob 'latency_*.csv'
"""

from __future__ import annotations

import argparse
import csv
import html
import math
import statistics
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AGENT_DIR = ROOT / "agent"

METRIC_LABELS = {
    "stt_transcription_ms": "STT transcription",
    "end_of_turn_ms": "End-of-turn",
    "llm_ttft_ms": "LLM TTFT",
    "tts_ttfb_ms": "TTS TTFB",
    "playback_latency_ms": "Playback",
    "pipeline_ms": "Pipeline sum (STT + LLM + TTS)",
    "total_with_eou_ms": "Pipeline + end-of-turn",
    "e2e_ms": "End-to-end",
}
METRICS = tuple(METRIC_LABELS)
TEXT_FIELDS = {
    "session_id",
    "config_label",
    "timestamp_utc",
    "llm_model",
    "stt_model",
    "tts_model",
}
COLORS = (
    "#4f46e5",
    "#0f766e",
    "#b45309",
    "#be123c",
    "#0369a1",
    "#7c3aed",
    "#15803d",
)


@dataclass
class Dataset:
    path: Path
    rows: list[dict[str, object]]
    label: str


def parse_number(value: str) -> float | None:
    cleaned = (value or "").strip()
    if not cleaned:
        return None
    try:
        return float(cleaned)
    except ValueError:
        return None


def load_dataset(path: Path) -> Dataset | None:
    with path.open(newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        if not reader.fieldnames:
            return None

        rows: list[dict[str, object]] = []
        for raw in reader:
            if None in raw:
                continue

            row: dict[str, object] = {}
            for key, value in raw.items():
                field = key.strip()
                text = (value or "").strip()
                if field == "turn":
                    row[field] = int(text) if text.isdigit() else None
                elif field in TEXT_FIELDS:
                    row[field] = text or None
                elif field in METRICS:
                    row[field] = parse_number(text)

            if any(row.get(metric) is not None for metric in METRICS):
                rows.append(row)

    if not rows:
        return None

    label = next(
        (str(row["config_label"]) for row in rows if row.get("config_label")),
        path.stem,
    )
    return Dataset(path=path, rows=rows, label=label)


def values_for(dataset: Dataset, metric: str) -> list[float]:
    return [float(row[metric]) for row in dataset.rows if row.get(metric) is not None]


def stats(values: Iterable[float]) -> dict[str, float | int | None]:
    ordered = sorted(values)
    if not ordered:
        return {
            "count": 0,
            "mean": None,
            "median": None,
            "p95": None,
            "min": None,
            "max": None,
        }
    index = max(0, math.ceil(0.95 * len(ordered)) - 1)
    return {
        "count": len(ordered),
        "mean": round(statistics.fmean(ordered), 1),
        "median": round(statistics.median(ordered), 1),
        "p95": round(ordered[index], 1),
        "min": round(ordered[0], 1),
        "max": round(ordered[-1], 1),
    }


def fmt(value: float | int | None) -> str:
    if value is None:
        return "—"
    if isinstance(value, int):
        return str(value)
    return f"{value:.1f}"


def session_count(dataset: Dataset) -> int:
    sessions = {str(row["session_id"]) for row in dataset.rows if row.get("session_id")}
    return len(sessions) or 1


def duplicate_turns(dataset: Dataset) -> int:
    keys = [
        (str(row.get("session_id") or dataset.path.name), row.get("turn"))
        for row in dataset.rows
        if row.get("turn") is not None
    ]
    counts = Counter(keys)
    return sum(1 for count in counts.values() if count > 1)


def missing_e2e(dataset: Dataset) -> int:
    return sum(1 for row in dataset.rows if row.get("e2e_ms") is None)


def slug(value: str) -> str:
    cleaned = "".join(
        character if character.isalnum() else "-" for character in value.lower()
    )
    return "-".join(part for part in cleaned.split("-") if part) or "dataset"


def write_line_chart(
    path: Path,
    title: str,
    values: list[float],
    color: str = COLORS[0],
) -> bool:
    if not values:
        return False

    width, height = 960, 340
    left, right, top, bottom = 72, 28, 52, 52
    plot_width = width - left - right
    plot_height = height - top - bottom

    low, high = min(values), max(values)
    if high == low:
        low -= 1
        high += 1
    padding = (high - low) * 0.08
    low -= padding
    high += padding

    def x(index: int) -> float:
        if len(values) == 1:
            return left + plot_width / 2
        return left + (index / (len(values) - 1)) * plot_width

    def y(value: float) -> float:
        return top + plot_height - ((value - low) / (high - low)) * plot_height

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {width} {height}" role="img">',
        f"<title>{html.escape(title)}</title>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="{left}" y="28" font-family="Inter, Arial, sans-serif" '
        f'font-size="16" font-weight="700" fill="#0f172a">'
        f"{html.escape(title)}</text>",
    ]

    for step in range(5):
        value = low + (high - low) * step / 4
        y_pos = y(value)
        parts.append(
            f'<line x1="{left}" y1="{y_pos:.1f}" x2="{width - right}" '
            f'y2="{y_pos:.1f}" stroke="#e2e8f0" stroke-width="1"/>'
        )
        parts.append(
            f'<text x="{left - 10}" y="{y_pos + 4:.1f}" '
            f'text-anchor="end" font-family="Inter, Arial, sans-serif" '
            f'font-size="11" fill="#64748b">{value:.0f}</text>'
        )

    points = " ".join(
        f"{x(index):.1f},{y(value):.1f}" for index, value in enumerate(values)
    )
    parts.append(
        f'<polyline points="{points}" fill="none" stroke="{color}" '
        'stroke-width="3" stroke-linejoin="round" stroke-linecap="round"/>'
    )
    for index, value in enumerate(values):
        parts.append(
            f'<circle cx="{x(index):.1f}" cy="{y(value):.1f}" r="4" '
            f'fill="#ffffff" stroke="{color}" stroke-width="2"/>'
        )

    parts.append(
        f'<text x="{left}" y="{height - 16}" font-family="Inter, Arial, '
        'sans-serif" font-size="11" fill="#64748b">Turn index</text>'
    )
    parts.append(
        f'<text x="18" y="{top + plot_height / 2:.1f}" '
        'transform="rotate(-90 18 '
        f'{top + plot_height / 2:.1f})" text-anchor="middle" '
        'font-family="Inter, Arial, sans-serif" font-size="11" '
        'fill="#64748b">Milliseconds</text>'
    )
    parts.append("</svg>")

    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
    return True


def write_bar_chart(
    path: Path,
    title: str,
    data: list[tuple[str, float]],
) -> bool:
    if not data:
        return False

    width = 960
    row_height = 46
    height = max(260, 90 + row_height * len(data))
    left, right, top = 250, 90, 54
    plot_width = width - left - right
    maximum = max(value for _, value in data) or 1

    parts = [
        '<svg xmlns="http://www.w3.org/2000/svg" '
        f'viewBox="0 0 {width} {height}" role="img">',
        f"<title>{html.escape(title)}</title>",
        '<rect width="100%" height="100%" fill="#ffffff"/>',
        f'<text x="24" y="30" font-family="Inter, Arial, sans-serif" '
        f'font-size="16" font-weight="700" fill="#0f172a">'
        f"{html.escape(title)}</text>",
    ]

    for index, (label, value) in enumerate(data):
        y = top + index * row_height
        bar_width = (value / maximum) * plot_width
        color = COLORS[index % len(COLORS)]
        parts.append(
            f'<text x="{left - 12}" y="{y + 17}" text-anchor="end" '
            'font-family="Inter, Arial, sans-serif" font-size="12" '
            f'fill="#334155">{html.escape(label)}</text>'
        )
        parts.append(
            f'<rect x="{left}" y="{y}" width="{bar_width:.1f}" '
            f'height="24" rx="7" fill="{color}" opacity="0.88"/>'
        )
        parts.append(
            f'<text x="{left + bar_width + 8:.1f}" y="{y + 17}" '
            'font-family="Inter, Arial, sans-serif" font-size="12" '
            f'font-weight="700" fill="#0f172a">{value:.0f} ms</text>'
        )

    parts.append("</svg>")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(parts), encoding="utf-8")
    return True


def build_report(
    datasets: list[Dataset],
    charts: dict[str, Path],
    output: Path,
) -> None:
    lines = [
        "# Latency results",
        "",
        (
            "Generated on "
            f"{datetime.now(timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
            "from the raw CSV files listed below. No values are synthetic."
        ),
        "",
        "## Summary",
        "",
        (
            "| Dataset | Rows | Sessions | E2E mean | E2E median | "
            "E2E P95 | LLM TTFT mean | TTS TTFB mean |"
        ),
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]

    for dataset in datasets:
        e2e = stats(values_for(dataset, "e2e_ms"))
        llm = stats(values_for(dataset, "llm_ttft_ms"))
        tts = stats(values_for(dataset, "tts_ttfb_ms"))
        lines.append(
            f"| `{dataset.path.name}` | {len(dataset.rows)} | "
            f"{session_count(dataset)} | {fmt(e2e['mean'])} | "
            f"{fmt(e2e['median'])} | {fmt(e2e['p95'])} | "
            f"{fmt(llm['mean'])} | {fmt(tts['mean'])} |"
        )

    lines.extend(
        [
            "",
            "All values are milliseconds. End-to-end latency includes "
            "endpointing, network transport, and playback, so it is larger "
            "than the sum of the model stages.",
            "",
            "## Charts",
            "",
        ]
    )
    for title, path in charts.items():
        relative = path.relative_to(output.parent)
        lines.append(f"- [{title}]({relative.as_posix()})")

    lines.extend(["", "## Per-dataset detail", ""])
    for dataset in datasets:
        lines.append(f"### `{dataset.path.name}`")
        lines.append("")
        lines.append(
            f"Label: `{dataset.label}` · rows: {len(dataset.rows)} · "
            f"sessions: {session_count(dataset)} · "
            f"missing E2E: {missing_e2e(dataset)} · "
            f"duplicate turn keys: {duplicate_turns(dataset)}"
        )
        lines.append("")
        lines.append("| Metric | Count | Mean | Median | P95 | Min | Max |")
        lines.append("| --- | ---: | ---: | ---: | ---: | ---: | ---: |")
        for metric, label in METRIC_LABELS.items():
            metric_stats = stats(values_for(dataset, metric))
            if metric_stats["count"] == 0:
                continue
            lines.append(
                f"| {label} | {metric_stats['count']} | "
                f"{fmt(metric_stats['mean'])} | "
                f"{fmt(metric_stats['median'])} | "
                f"{fmt(metric_stats['p95'])} | "
                f"{fmt(metric_stats['min'])} | "
                f"{fmt(metric_stats['max'])} |"
            )
        lines.append("")

    lines.extend(
        [
            "## Interpretation",
            "",
            "- The target is `TTFT_STT + TTFT_LLM + TTFB_TTS < 500 ms`.",
            "- Older exports only contain `e2e_ms`, `llm_ttft_ms`, and "
            "`tts_ttfb_ms`; they cannot prove the per-stage target because "
            "STT and end-of-turn time were not recorded.",
            "- New runs write `latency_turns.csv` with STT, end-of-turn, LLM, "
            "TTS, pipeline, and end-to-end columns plus a session id.",
            "- Files with reset turn numbers (for example several sessions "
            "appended to one file) are reported as data-quality warnings, not "
            "as a single continuous run.",
            "- Do not compare datasets recorded with different pipeline "
            "settings as if they were the same experiment.",
            "",
            "## Reproduce",
            "",
            "```bash",
            "cd agent",
            "python scripts/analyze_latency.py",
            "```",
            "",
            "The script reads `latency_*.csv` and writes this report plus "
            "SVG charts. It uses only the Python standard library.",
            "",
        ]
    )

    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text("\n".join(lines), encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "files",
        nargs="*",
        type=Path,
        help="CSV files to analyze (default: agent/latency_*.csv)",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ROOT / "docs" / "LATENCY_RESULTS.md",
        help="Markdown report path",
    )
    parser.add_argument(
        "--charts",
        type=Path,
        default=ROOT / "docs" / "charts",
        help="Directory for generated SVG charts",
    )
    args = parser.parse_args()

    files = args.files or sorted(AGENT_DIR.glob("latency_*.csv"))
    datasets: list[Dataset] = []
    for path in files:
        if not path.exists():
            print(f"Skipping missing file: {path}")
            continue
        dataset = load_dataset(path)
        if dataset is None:
            print(f"Skipping file without metric rows: {path}")
            continue
        datasets.append(dataset)

    if not datasets:
        print("No latency CSV files with metric rows were found.")
        return 1

    charts: dict[str, Path] = {}
    for dataset in datasets:
        chart_path = args.charts / f"e2e-{slug(dataset.path.stem)}.svg"
        if write_line_chart(
            chart_path,
            f"End-to-end latency — {dataset.label}",
            values_for(dataset, "e2e_ms"),
        ):
            charts[f"E2E — {dataset.label}"] = chart_path

    means = [
        (dataset.label, stats(values_for(dataset, "e2e_ms"))["mean"])
        for dataset in datasets
        if stats(values_for(dataset, "e2e_ms"))["mean"] is not None
    ]
    mean_chart = args.charts / "e2e-means.svg"
    if write_bar_chart(
        mean_chart,
        "Mean end-to-end latency by dataset",
        [(label, float(value)) for label, value in means],
    ):
        charts["Mean E2E by dataset"] = mean_chart

    build_report(datasets, charts, args.out)
    print(f"Wrote {args.out}")
    print(f"Wrote {len(charts)} chart(s) to {args.charts}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
