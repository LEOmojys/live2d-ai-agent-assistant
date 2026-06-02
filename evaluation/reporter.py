from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Any

from evaluation.data_loader import Scenario
from evaluation.scorer import TurnResult, summarize_scores


@dataclass(slots=True)
class ScenarioReport:
    scenario_id: str
    name: str
    category: str
    passed: bool
    average_latency_ms: float
    scores: dict[str, float]
    turns: list[TurnResult]

    def as_dict(self) -> dict[str, Any]:
        return {
            "scenario_id": self.scenario_id,
            "name": self.name,
            "category": self.category,
            "passed": self.passed,
            "average_latency_ms": self.average_latency_ms,
            "scores": self.scores,
            "turns": [turn.as_dict() for turn in self.turns],
        }


def create_run_directory(base_dir: str | Path) -> Path:
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    run_dir = Path(base_dir) / timestamp
    run_dir.mkdir(parents=True, exist_ok=False)
    (run_dir / "scenarios").mkdir(parents=True, exist_ok=True)
    return run_dir


def build_scenario_report(scenario: Scenario, turn_results: list[TurnResult]) -> ScenarioReport:
    average_latency = 0.0
    if turn_results:
        average_latency = round(sum(turn.latency_ms for turn in turn_results) / len(turn_results), 2)
    return ScenarioReport(
        scenario_id=scenario.id,
        name=scenario.name,
        category=scenario.category,
        passed=all(turn.passed for turn in turn_results),
        average_latency_ms=average_latency,
        scores=summarize_scores(turn_results),
        turns=turn_results,
    )


def write_reports(
    run_dir: Path,
    dataset_path: str,
    mode: str,
    scenario_reports: list[ScenarioReport],
) -> dict[str, Any]:
    scenario_payloads = [report.as_dict() for report in scenario_reports]
    for payload in scenario_payloads:
        scenario_path = run_dir / "scenarios" / f"{payload['scenario_id']}.json"
        scenario_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = _build_summary(scenario_reports)
    report_payload = {
        "dataset": dataset_path,
        "mode": mode,
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "summary": summary,
        "scenarios": scenario_payloads,
    }

    (run_dir / "report.json").write_text(
        json.dumps(report_payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (run_dir / "report.md").write_text(_build_markdown(report_payload), encoding="utf-8")
    return report_payload


def print_summary(report_payload: dict[str, Any]) -> None:
    summary = report_payload["summary"]
    print(
        f"Evaluation complete: {summary['passed']}/{summary['total_scenarios']} scenarios passed "
        f"in mode={report_payload['mode']}"
    )
    for metric, value in summary["aggregate_scores"].items():
        print(f"- {metric}: {value}")


def _build_summary(scenario_reports: list[ScenarioReport]) -> dict[str, Any]:
    aggregate_buckets: dict[str, list[float]] = {}
    for report in scenario_reports:
        for key, value in report.scores.items():
            aggregate_buckets.setdefault(key, []).append(value)

    aggregate_scores = {
        key: round(sum(values) / len(values), 2)
        for key, values in aggregate_buckets.items()
        if values
    }
    return {
        "total_scenarios": len(scenario_reports),
        "passed": sum(1 for report in scenario_reports if report.passed),
        "failed": sum(1 for report in scenario_reports if not report.passed),
        "aggregate_scores": aggregate_scores,
    }


def _build_markdown(report_payload: dict[str, Any]) -> str:
    lines = [
        "# Evaluation Report",
        "",
        f"- Dataset: `{report_payload['dataset']}`",
        f"- Mode: `{report_payload['mode']}`",
        f"- Generated at: `{report_payload['generated_at']}`",
        "",
        "## Scenario Summary",
        "",
        "| Scenario | Category | Passed | Avg Latency (ms) | Scores |",
        "|---|---|---:|---:|---|",
    ]
    for scenario in report_payload["scenarios"]:
        score_text = ", ".join(f"{key}={value}" for key, value in scenario["scores"].items())
        lines.append(
            f"| {scenario['name']} | {scenario['category']} | {'✅' if scenario['passed'] else '❌'} | "
            f"{scenario['average_latency_ms']} | {score_text} |"
        )
    return "\n".join(lines) + "\n"
