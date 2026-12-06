"""Full quote chain: draft -> compute -> approve -> export, all local and deterministic."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping, Sequence

from .approval import ApprovalStub
from .catalog import Catalog
from .exporters import write_quote_csv, write_xlsx
from .models import ApprovalRecord, ComputedLine, LineItem, QuoteComputation
from .pricing import compute_quote


@dataclass(frozen=True)
class ExportBundle:
    quote_id: str
    csv_path: Path
    xlsx_path: Path
    computation: QuoteComputation
    approvals: tuple[ApprovalRecord, ...]


def _summary_rows(bundle_case: Mapping[str, Any], computation: QuoteComputation) -> list[list[Any]]:
    return [
        ["field", "value"],
        ["quote_id", computation.quote_id],
        ["member_tier", str(bundle_case.get("member_tier", ""))],
        ["new_member", str(bool(bundle_case.get("new_member", False))).lower()],
        ["subtotal_cents", computation.subtotal_cents],
        ["discount_cents", computation.discount_cents],
        ["fee_cents", computation.fee_cents],
        ["tax_cents", computation.tax_cents],
        ["total_cents", computation.total_cents],
        ["applied_rules", ",".join(computation.applied_rules)],
    ]


def export_computation(
    case: Mapping[str, Any],
    computation: QuoteComputation,
    approvals: Sequence[ApprovalRecord],
    out_dir: Path,
) -> ExportBundle:
    quote_id = computation.quote_id
    rows = [line.to_row() for line in computation.lines]
    csv_path = out_dir / "csv" / f"{quote_id}.csv"
    xlsx_path = out_dir / "xlsx" / f"{quote_id}.xlsx"
    write_quote_csv(csv_path, quote_id, rows)
    write_xlsx(
        xlsx_path,
        [
            ("quote", [["line_no", "row_type", "ref_code", "quantity", "unit_price_cents", "amount_cents", "rule_id"], *rows]),
            ("summary", _summary_rows(case, computation)),
        ],
    )
    return ExportBundle(
        quote_id=quote_id,
        csv_path=csv_path,
        xlsx_path=xlsx_path,
        computation=computation,
        approvals=tuple(approvals),
    )


def run_quote_flow(
    case: Mapping[str, Any],
    draft_payload: Mapping[str, Any],
    catalog: Catalog,
    approval: ApprovalStub,
    out_dir: Path,
) -> ExportBundle:
    items = [
        LineItem(
            product_code=str(raw["product_code"]),
            quantity=int(raw["quantity"]),
            unit_price_cents=int(raw["unit_price_cents"]),
        )
        for raw in (draft_payload.get("line_items") or [])
    ]
    computation = compute_quote(
        quote_id=str(case["id"]),
        line_items=items,
        member_tier=str(case.get("member_tier", "std")),
        new_member=bool(case.get("new_member", False)),
        catalog=catalog,
    )
    approvals = approval.review(computation)
    return export_computation(case, computation, approvals, out_dir)


def expected_rows(computation: QuoteComputation) -> list[list[Any]]:
    """Rows the export must contain, derived only from the computation."""
    return [list(line.to_row()) for line in computation.lines]


def line_amount(computation: QuoteComputation, row_type: str) -> int:
    for line in computation.lines:
        if line.row_type == row_type and line.ref_code == "TOTAL":
            return line.amount_cents
    raise KeyError(row_type)


def total_line(computation: QuoteComputation) -> ComputedLine:
    for line in computation.lines:
        if line.row_type == "total":
            return line
    raise KeyError("total")
