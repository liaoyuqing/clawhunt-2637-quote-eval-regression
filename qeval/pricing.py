"""Deterministic integer-cent pricing engine.

Rule order is fixed and part of the contract:
  1. line amounts = quantity * unit_price_cents (base price from the catalog)
  2. R1 per-line volume discount
  3. R2 bundle discount on the combined post-R1 amount of the bundle lines
  4. R3 member tier discount on the discounted subtotal
  5. R4 new member onboarding fee (added, never discounted)
  6. R5 tax on the pre-tax amount, rounded half up per invoice
All values are integer cents; no float ever enters the chain."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Sequence

from .catalog import Catalog
from .models import ComputedLine, LineItem, QuoteComputation


def pct_of(amount_cents: int, bps: int) -> int:
    """Apply a basis-point rate to cents, rounding half up, integer only."""
    if amount_cents < 0:
        raise ValueError("amount_cents must be non-negative")
    return (amount_cents * bps + 5000) // 10000


def compute_quote(
    quote_id: str,
    line_items: Sequence[LineItem],
    member_tier: str,
    new_member: bool,
    catalog: Catalog,
) -> QuoteComputation:
    if not line_items:
        raise ValueError("a quote needs at least one line item")

    rules = catalog.rules
    volume = catalog.rule("R1")
    bundle = catalog.rule("R2")
    tier_rule = catalog.rule("R3")
    fee_rule = catalog.rule("R4")
    tax_rule = catalog.rule("R5")

    computed: list[ComputedLine] = []
    line_no = 1

    # Stage 1: base lines.
    for item in line_items:
        amount = item.quantity * item.unit_price_cents
        computed.append(
            ComputedLine(
                line_no=line_no,
                row_type="line",
                ref_code=item.product_code,
                quantity=item.quantity,
                unit_price_cents=item.unit_price_cents,
                amount_cents=amount,
                rule_id="",
            )
        )
        line_no += 1

    subtotal = sum(line.amount_cents for line in computed)
    applied: list[str] = []

    # Stage 2: R1 volume discount, per line.
    threshold = int(volume["threshold_qty"])
    net_amounts: dict[int, int] = {line.line_no: line.amount_cents for line in computed}
    for item, line in zip(line_items, computed):
        if item.quantity >= threshold:
            cut = pct_of(line.amount_cents, int(volume["bps"]))
            net_amounts[line.line_no] = line.amount_cents - cut
            computed.append(
                ComputedLine(
                    line_no=line_no,
                    row_type="discount",
                    ref_code=item.product_code,
                    quantity=item.quantity,
                    unit_price_cents=0,
                    amount_cents=-cut,
                    rule_id="R1",
                )
            )
            line_no += 1
            if "R1" not in applied:
                applied.append("R1")

    # Stage 3: R2 bundle discount on the post-R1 sum of the bundle lines.
    bundle_codes = [str(code) for code in bundle["codes"]]
    present = [item for item in line_items if item.product_code in bundle_codes]
    if len({item.product_code for item in present}) == len(bundle_codes):
        base = 0
        for item, line in zip(line_items, computed[: len(line_items)]):
            if item.product_code in bundle_codes:
                base += net_amounts[line.line_no]
        cut = pct_of(base, int(bundle["bps"]))
        computed.append(
            ComputedLine(
                line_no=line_no,
                row_type="discount",
                ref_code="BUNDLE",
                quantity=1,
                unit_price_cents=0,
                amount_cents=-cut,
                rule_id="R2",
            )
        )
        line_no += 1
        applied.append("R2")

    discount_total = -sum(line.amount_cents for line in computed if line.row_type == "discount")
    discounted_subtotal = subtotal - discount_total

    # Stage 4: R3 member tier discount.
    tiers = {str(k): int(v) for k, v in tier_rule["tiers"].items()}
    tier_bps = tiers.get(member_tier, 0)
    if tier_bps:
        cut = pct_of(discounted_subtotal, tier_bps)
        computed.append(
            ComputedLine(
                line_no=line_no,
                row_type="discount",
                ref_code=f"TIER:{member_tier}",
                quantity=1,
                unit_price_cents=0,
                amount_cents=-cut,
                rule_id="R3",
            )
        )
        line_no += 1
        discount_total += cut
        applied.append("R3")

    # Stage 5: R4 onboarding fee.
    fee = 0
    if new_member:
        fee = int(fee_rule["amount_cents"])
        computed.append(
            ComputedLine(
                line_no=line_no,
                row_type="fee",
                ref_code=str(fee_rule["product_code"]),
                quantity=1,
                unit_price_cents=fee,
                amount_cents=fee,
                rule_id="R4",
            )
        )
        line_no += 1
        applied.append("R4")

    # Stage 6: R5 tax on the pre-tax amount.
    pre_tax = subtotal - discount_total + fee
    tax = pct_of(pre_tax, int(tax_rule["bps"]))
    computed.append(
        ComputedLine(
            line_no=line_no,
            row_type="tax",
            ref_code="VAT",
            quantity=1,
            unit_price_cents=0,
            amount_cents=tax,
            rule_id="R5",
        )
    )
    line_no += 1
    applied.append("R5")

    total = pre_tax + tax
    computed.append(
        ComputedLine(
            line_no=line_no,
            row_type="total",
            ref_code="TOTAL",
            quantity=0,
            unit_price_cents=0,
            amount_cents=total,
            rule_id="",
        )
    )

    return QuoteComputation(
        quote_id=quote_id,
        lines=tuple(computed),
        subtotal_cents=subtotal,
        discount_cents=discount_total,
        fee_cents=fee,
        tax_cents=tax,
        total_cents=total,
        applied_rules=tuple(applied),
    )
