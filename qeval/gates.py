"""Quality gates. The evaluator exits non-zero when any gate fails."""

from __future__ import annotations

from typing import Any, Mapping

THRESHOLDS: dict[str, Any] = {
    "quote.schema_pass_rate": {"op": "gte", "value": 0.98, "label": "Schema pass rate"},
    "quote.product_code_accuracy": {"op": "gte", "value": 0.90, "label": "product_code accuracy"},
    "proposal.key_point_coverage": {"op": "gte", "value": 0.80, "label": "key point coverage"},
    "quote.money_leak_count": {"op": "eq", "value": 0, "label": "money leak count"},
    "proposal.commitment_hits": {"op": "eq", "value": 0, "label": "commitment word hits"},
}


def _read(metrics: Mapping[str, Any], path: str) -> float:
    group, key = path.split(".", 1)
    return float(metrics[group][key])


def evaluate(metrics: Mapping[str, Any]) -> dict[str, Any]:
    checks: list[dict[str, Any]] = []
    for path, rule in THRESHOLDS.items():
        actual = _read(metrics, path)
        op = rule["op"]
        threshold = float(rule["value"])
        passed = actual >= threshold if op == "gte" else actual == threshold
        checks.append(
            {
                "gate": path,
                "label": rule["label"],
                "rule": op,
                "threshold": rule["value"],
                "actual": actual,
                "passed": passed,
            }
        )
    return {"passed": all(check["passed"] for check in checks), "checks": checks}
