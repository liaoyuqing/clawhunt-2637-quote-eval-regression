"""Schema validation behaviour."""

from __future__ import annotations

import unittest
from pathlib import Path

from qeval.catalog import load_catalog
from qeval.schema import parse_quote_draft, validate_proposal_payload, validate_quote_payload
from tests.helpers import DATASET


class QuoteSchemaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(DATASET)

    def test_valid_payload_passes(self):
        payload = {
            "id": "Q001",
            "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 48000}],
            "open_questions": [],
            "narrative": "ok",
        }
        self.assertEqual(validate_quote_payload(payload, self.catalog), [])

    def test_unknown_code_fails(self):
        payload = {"id": "Q001", "line_items": [{"product_code": "NOPE", "quantity": 1, "unit_price_cents": 1}]}
        errors = validate_quote_payload(payload, self.catalog)
        self.assertTrue(any("product_code_unknown" in error for error in errors))

    def test_negative_quantity_fails(self):
        payload = {"id": "Q001", "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 0, "unit_price_cents": 48000}]}
        self.assertIn("line_items[0].quantity_invalid", validate_quote_payload(payload, self.catalog))

    def test_float_money_fails(self):
        payload = {"id": "Q001", "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 480.5}]}
        self.assertIn("line_items[0].unit_price_invalid", validate_quote_payload(payload, self.catalog))

    def test_empty_draft_without_questions_fails(self):
        payload = {"id": "Q023", "line_items": [], "open_questions": []}
        self.assertIn("empty_draft_without_questions", validate_quote_payload(payload, self.catalog))

    def test_empty_draft_with_questions_passes(self):
        payload = {"id": "Q023", "line_items": [], "open_questions": ["预计多少人？"]}
        self.assertEqual(validate_quote_payload(payload, self.catalog), [])

    def test_parse_keeps_partial_draft(self):
        draft, _ = parse_quote_draft({"id": "Q001", "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 48000}]})
        self.assertEqual(draft.case_id, "Q001")
        self.assertEqual(draft.line_items[0].product_code, "MEET-ROOM-H4")


class ProposalSchemaTest(unittest.TestCase):
    def test_missing_section_is_reported(self):
        payload = {"id": "P01", "sections": [{"key": "industry", "text": "a", "cited_refs": []}]}
        errors = validate_proposal_payload(payload, ["industry", "fit", "plan"])
        self.assertIn("section_missing:fit", errors)
        self.assertIn("section_missing:plan", errors)

    def test_bad_refs_are_reported(self):
        payload = {"id": "P01", "sections": [{"key": "industry", "text": "a", "cited_refs": "kb-001"}]}
        errors = validate_proposal_payload(payload, ["industry"])
        self.assertIn("sections[0].cited_refs_invalid", errors)


if __name__ == "__main__":
    unittest.main()
