"""Value objects shared by the evaluator, the pricing engine and the exporters."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable, Mapping, Sequence


@dataclass(frozen=True)
class LineItem:
    """One draft line item, exactly as the drafting step produced it."""

    product_code: str
    quantity: int
    unit_price_cents: int

    def to_dict(self) -> dict[str, Any]:
        return {
            "product_code": self.product_code,
            "quantity": self.quantity,
            "unit_price_cents": self.unit_price_cents,
        }


@dataclass(frozen=True)
class QuoteDraft:
    """A quote draft before any money is computed."""

    case_id: str
    line_items: tuple[LineItem, ...] = ()
    open_questions: tuple[str, ...] = ()
    narrative: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.case_id,
            "line_items": [item.to_dict() for item in self.line_items],
            "open_questions": list(self.open_questions),
            "narrative": self.narrative,
        }


@dataclass(frozen=True)
class ComputedLine:
    """One exported money row, always in integer cents."""

    line_no: int
    row_type: str  # line | discount | fee | tax | total
    ref_code: str
    quantity: int
    unit_price_cents: int
    amount_cents: int
    rule_id: str

    def to_row(self) -> list[Any]:
        return [
            self.line_no,
            self.row_type,
            self.ref_code,
            self.quantity,
            self.unit_price_cents,
            self.amount_cents,
            self.rule_id,
        ]


@dataclass(frozen=True)
class QuoteComputation:
    """Result of the deterministic pricing engine for one quote."""

    quote_id: str
    lines: tuple[ComputedLine, ...]
    subtotal_cents: int
    discount_cents: int
    fee_cents: int
    tax_cents: int
    total_cents: int
    applied_rules: tuple[str, ...]

    def all_amounts(self) -> Iterable[int]:
        """Every money value that must survive the export round trip."""
        for line in self.lines:
            yield line.amount_cents
        yield self.subtotal_cents
        yield self.discount_cents
        yield self.fee_cents
        yield self.tax_cents
        yield self.total_cents


@dataclass(frozen=True)
class ApprovalRecord:
    """One entry in the (stubbed) approval trail."""

    role: str
    decision: str
    note: str


def iter_expected_codes(case: Mapping[str, Any]) -> Sequence[str]:
    expected = case.get("expected") or {}
    items = expected.get("line_items") or []
    return [str(item.get("product_code", "")) for item in items]
