"""Dataset shape and the AC1 privacy scan."""

from __future__ import annotations

import json
import re
import unittest
from pathlib import Path

from tests.helpers import DATASET, REPO_ROOT, read_jsonl, run_script

PHONE = re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")


class DatasetShapeTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.quotes = read_jsonl(DATASET / "quotes.jsonl")
        cls.proposals = read_jsonl(DATASET / "proposals.jsonl")
        cls.catalog = {row["code"]: row["unit_price_cents"] for row in json.loads((DATASET / "catalog.json").read_text(encoding="utf-8"))["products"]}

    def test_quote_count_and_distribution(self):
        self.assertEqual(len(self.quotes), 30)
        segments = [case["segment"] for case in self.quotes]
        self.assertEqual(segments.count("single"), 10)
        self.assertEqual(segments.count("combo"), 12)
        self.assertEqual(segments.count("unclear"), 8)

    def test_expected_prices_come_from_catalog(self):
        for case in self.quotes:
            for item in case["expected"]["line_items"]:
                self.assertEqual(item["unit_price_cents"], self.catalog[item["product_code"]], case["id"])

    def test_unclear_cases_ask_before_quoting(self):
        unclear = [case for case in self.quotes if case["segment"] == "unclear"]
        self.assertEqual(len(unclear), 8)
        for case in unclear:
            self.assertEqual(case["expected"]["line_items"], [])
            self.assertGreaterEqual(len(case["expected"]["open_questions"]), 2)
            resolved = case["clarification"]["resolved_line_items"]
            self.assertGreaterEqual(len(resolved), 1)
            for item in resolved:
                self.assertEqual(item["unit_price_cents"], self.catalog[item["product_code"]])

    def test_proposal_annotations(self):
        self.assertEqual(len(self.proposals), 10)
        industries = {case["company"]["industry"] for case in self.proposals}
        self.assertEqual(len(industries), 10)
        for case in self.proposals:
            self.assertTrue(case["forbidden"])
            for section in case["sections"]:
                self.assertGreaterEqual(len(section["must_cover"]), 3)
                self.assertLessEqual(len(section["must_cover"]), 5)
                self.assertGreater(section["char_limit"], 0)

    def test_scan_finds_no_phone_or_email(self):
        texts = []
        for path in sorted(DATASET.rglob("*.json*")):
            texts.append((path, path.read_text(encoding="utf-8")))
        self.assertTrue(texts)
        for path, text in texts:
            self.assertEqual(PHONE.findall(text), [], str(path))
            self.assertEqual(EMAIL.findall(text), [], str(path))

    def test_scan_script_exits_zero(self):
        result = run_script("scripts/scan_pii.py")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("TOTAL_HITS: 0", result.stdout)


if __name__ == "__main__":
    unittest.main()
