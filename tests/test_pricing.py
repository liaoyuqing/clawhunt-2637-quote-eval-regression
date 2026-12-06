"""Integer-cent pricing: rounding, the five rules, and chain invariants."""

from __future__ import annotations

import unittest

from qeval.catalog import load_catalog
from qeval.dataset import load_quotes
from qeval.drafting import ReplayStubDrafter
from qeval.models import LineItem
from qeval.pricing import compute_quote, pct_of
from tests.helpers import DATASET


def draft_items(case):
    draft = stub.draft_quote(case)
    items = draft.get("line_items") or (case.get("clarification") or {}).get("resolved_line_items") or []
    return [
        LineItem(
            product_code=item["product_code"],
            quantity=int(item["quantity"]),
            unit_price_cents=int(item["unit_price_cents"]),
        )
        for item in items
    ]


catalog = load_catalog(DATASET)
stub = ReplayStubDrafter.from_files(
    DATASET / "stub_outputs" / "quotes.jsonl",
    DATASET / "stub_outputs" / "proposals.jsonl",
)


class RoundingTest(unittest.TestCase):
    def test_half_up(self):
        self.assertEqual(pct_of(1, 5000), 1)
        self.assertEqual(pct_of(3, 5000), 2)
        self.assertEqual(pct_of(100, 600), 6)
        self.assertEqual(pct_of(0, 600), 0)

    def test_negative_amount_rejected(self):
        with self.assertRaises(ValueError):
            pct_of(-1, 100)


class RuleTest(unittest.TestCase):
    def test_volume_rule_starts_at_threshold(self):
        below = compute_quote("T1", [LineItem("SPACE-DAYPASS", 9, 12000)], "std", False, catalog)
        at = compute_quote("T2", [LineItem("SPACE-DAYPASS", 10, 12000)], "std", False, catalog)
        self.assertEqual(below.subtotal_cents, 108000)
        self.assertEqual(below.discount_cents, 0)
        self.assertEqual(at.subtotal_cents, 120000)
        self.assertEqual(at.discount_cents, 3600)

    def test_bundle_rule_needs_both_codes(self):
        only_one = compute_quote("T3", [LineItem("MEET-ROOM-H4", 1, 48000)], "std", False, catalog)
        both = compute_quote(
            "T4",
            [LineItem("MEET-ROOM-H4", 1, 48000), LineItem("CATERING-STD", 30, 5800)],
            "std",
            False,
            catalog,
        )
        self.assertEqual(only_one.discount_cents, 0)
        # R1 turns on for the 30 guests first (3% of 174000 = 5220); R2 then takes
        # 8% of 48000 + 168780 = 216780, which is 17342. Total discount 22562.
        self.assertEqual(both.discount_cents, 22562)

    def test_member_tier_rates(self):
        std = compute_quote("T5", [LineItem("MEMBER-SEAT-STD", 1, 1280000)], "std", False, catalog)
        gold = compute_quote("T6", [LineItem("MEMBER-SEAT-STD", 1, 1280000)], "gold", False, catalog)
        platinum = compute_quote("T7", [LineItem("MEMBER-SEAT-STD", 1, 1280000)], "platinum", False, catalog)
        self.assertEqual(std.discount_cents, 0)
        self.assertEqual(gold.discount_cents, 25600)
        self.assertEqual(platinum.discount_cents, 64000)

    def test_new_member_fee_is_added_not_discounted(self):
        result = compute_quote("T8", [LineItem("MEMBER-SEAT-STD", 1, 1280000)], "std", True, catalog)
        self.assertEqual(result.fee_cents, 120000)
        self.assertEqual(result.discount_cents, 0)
        self.assertEqual(result.total_cents, 1484000)

    def test_tax_applies_to_pre_tax_amount(self):
        result = compute_quote("T9", [LineItem("SPACE-DAYPASS", 10, 12000)], "std", False, catalog)
        self.assertEqual(result.subtotal_cents, 120000)
        self.assertEqual(result.discount_cents, 3600)
        self.assertEqual(result.tax_cents, 6984)
        self.assertEqual(result.total_cents, 123384)


class ChainInvariantTest(unittest.TestCase):
    def test_every_case_balances(self):
        for case in load_quotes(DATASET):
            items = draft_items(case)
            result = compute_quote(
                str(case["id"]),
                items,
                str(case.get("member_tier", "std")),
                bool(case.get("new_member", False)),
                catalog,
            )
            exported = sum(line.amount_cents for line in result.lines if line.row_type != "total")
            self.assertEqual(exported, result.total_cents, case["id"])
            self.assertEqual(
                result.total_cents,
                result.subtotal_cents - result.discount_cents + result.fee_cents + result.tax_cents,
                case["id"],
            )

    def test_empty_quote_rejected(self):
        with self.assertRaises(ValueError):
            compute_quote("T0", [], "std", False, catalog)


if __name__ == "__main__":
    unittest.main()
