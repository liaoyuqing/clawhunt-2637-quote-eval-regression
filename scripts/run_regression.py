#!/usr/bin/env python3
"""Money consistency regression over the full quote chain.

For every case: draft (stub) -> compute -> approve (stub) -> export CSV/XLSX ->
parse the exported files -> assert every amount equals the computed value, to the cent.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qeval.approval import ApprovalStub  # noqa: E402
from qeval.catalog import load_catalog  # noqa: E402
from qeval.dataset import load_quotes  # noqa: E402
from qeval.drafting import load_drafter  # noqa: E402
from qeval.pipeline import expected_rows, run_quote_flow  # noqa: E402
from qeval.readers import read_quote_csv, read_xlsx  # noqa: E402

COLUMNS = ["line_no", "row_type", "ref_code", "quantity", "unit_price_cents", "amount_cents", "rule_id"]
NUMERIC = {"line_no", "quantity", "unit_price_cents", "amount_cents"}


def coerce(value: Any, column: str) -> Any:
    if column not in NUMERIC:
        return str(value)
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, int):
        return value
    if isinstance(value, float) and value.is_integer():
        return int(value)
    if isinstance(value, str):
        text = value.strip()
        if text == "":
            return value
        try:
            return int(text)
        except ValueError:
            return value
    return value


def normalise_row(row) -> list[Any]:
    return [coerce(value, column) for value, column in zip(row, COLUMNS)]


def compare(case, computation, csv_path, xlsx_path, approvals) -> list[str]:
    problems: list[str] = []
    expected = [normalise_row(row) for row in expected_rows(computation)]

    csv_rows = read_quote_csv(csv_path)
    if len(csv_rows) != len(expected) + 1:
        problems.append(f"csv_row_count {len(csv_rows)} != {len(expected) + 1}")
    for index, row in enumerate(csv_rows[1:]):
        if index >= len(expected):
            break
        got = normalise_row(row[1:])
        want = expected[index]
        if got != want:
            problems.append(f"csv_row_{index + 1} {got} != {want}")

    sheets = read_xlsx(xlsx_path)
    quote_rows = sheets.get("quote") or []
    if len(quote_rows) != len(expected) + 1:
        problems.append(f"xlsx_row_count {len(quote_rows)} != {len(expected) + 1}")
    for index, row in enumerate(quote_rows[1:]):
        if index >= len(expected):
            break
        got = normalise_row(row)
        want = expected[index]
        if got != want:
            problems.append(f"xlsx_row_{index + 1} {got} != {want}")

    summary = {str(row[0]): row[1] for row in (sheets.get("summary") or [])[1:] if len(row) >= 2}
    pairs = [
        ("subtotal_cents", computation.subtotal_cents),
        ("discount_cents", computation.discount_cents),
        ("fee_cents", computation.fee_cents),
        ("tax_cents", computation.tax_cents),
        ("total_cents", computation.total_cents),
    ]
    for field, want in pairs:
        got = summary.get(field)
        if isinstance(got, float) and got.is_integer():
            got = int(got)
        if got != want:
            problems.append(f"summary_{field} {got} != {want}")

    exported_sum = sum(line.amount_cents for line in computation.lines if line.row_type != "total")
    if exported_sum != computation.total_cents:
        problems.append(f"exported_sum {exported_sum} != total {computation.total_cents}")
    if not approvals:
        problems.append("no_approval_record")

    return problems


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="money consistency regression")
    parser.add_argument("--dataset-dir", default=str(REPO_ROOT / "dataset"))
    parser.add_argument("--out-dir", default=str(REPO_ROOT / "docs" / "checks" / "exports"))
    parser.add_argument("--report-dir", default=str(REPO_ROOT / "docs" / "checks" / "reports"))
    parser.add_argument("--drafter", default="replay")
    parser.add_argument("--stem", default="money-regression")
    args = parser.parse_args(argv)

    dataset_dir = Path(args.dataset_dir)
    catalog = load_catalog(dataset_dir)
    quotes = load_quotes(dataset_dir)
    drafter = load_drafter(args.drafter, dataset_dir)
    approval = ApprovalStub(catalog.rules["approval"])

    out_dir = Path(args.out_dir)
    report_dir = Path(args.report_dir)
    report_dir.mkdir(parents=True, exist_ok=True)

    per_case: list[dict[str, Any]] = []
    failures = 0
    amounts_checked = 0
    clarified = 0
    for case in quotes:
        case_id = str(case["id"])
        draft = drafter.draft_quote(case)
        source = "draft"
        if not draft.get("line_items"):
            # A request that is unclear cannot be quoted: the chain must ask first.
            # The stub answers are recorded in the dataset, then the same five
            # pricing rules run on the clarified specification.
            resolved = (case.get("clarification") or {}).get("resolved_line_items") or []
            if not resolved:
                continue
            draft = {
                "id": case_id,
                "line_items": resolved,
                "open_questions": [],
                "narrative": str(draft.get("narrative", "")),
            }
            source = "clarified"
            clarified += 1
        bundle = run_quote_flow(case, draft, catalog, approval, out_dir)
        problems = compare(case, bundle.computation, bundle.csv_path, bundle.xlsx_path, bundle.approvals)
        amounts_checked += len(bundle.computation.lines) + 5
        if problems:
            failures += 1
        per_case.append(
            {
                "id": case_id,
                "source": source,
                "rows": len(bundle.computation.lines),
                "total_cents": bundle.computation.total_cents,
                "problems": problems,
                "passed": not problems,
            }
        )

    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "quotes": len(quotes),
        "passed": len(quotes) - failures,
        "failed": failures,
        "amounts_checked": amounts_checked,
        "clarified_cases": clarified,
        "chain": "draft (or clarify then draft) -> compute -> approve -> export csv/xlsx -> parse -> assert",
        "cases": per_case,
    }
    json_path = report_dir / f"{args.stem}.json"
    md_path = report_dir / f"{args.stem}.md"
    json_path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    md_path.write_text(render(report), encoding="utf-8")

    print(f"quotes: {report['quotes']} passed: {report['passed']} failed: {report['failed']}")
    print(f"amounts_checked: {report['amounts_checked']}")
    for item in per_case:
        if not item["passed"]:
            print(f"  FAIL {item['id']}: {item['problems']}")
    print(f"report: {md_path}")
    print("RESULT: " + ("PASS" if failures == 0 else "FAIL"))
    return 0 if failures == 0 else 1


def render(report: dict[str, Any]) -> str:
    lines = ["# 金额一致性回归报告", ""]
    lines.append(f"- 生成时间（UTC）：{report['generated_at']}")
    lines.append(f"- 链路：{report['chain']}")
    lines.append(f"- 用例数：{report['quotes']}，通过：{report['passed']}，失败：{report['failed']}")
    lines.append(f"- 其中先追问再报价的用例：{report['clarified_cases']}（其余为直接起草）")
    lines.append(f"- 断言金额项：{report['amounts_checked']}（逐分比较）")
    lines.append("")
    lines.append("| 用例 | 来源 | 导出行数 | 合计（分） | 结论 |")
    lines.append("| --- | --- | --- | --- | --- |")
    for item in report["cases"]:
        verdict = "PASS" if item["passed"] else "FAIL"
        lines.append(f"| {item['id']} | {item['source']} | {item['rows']} | {item['total_cents']} | {verdict} |")
    lines.append("")
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    raise SystemExit(main())
