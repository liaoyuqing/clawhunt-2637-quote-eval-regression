"""Export round trip: the files must hold exactly the computed cents."""

from __future__ import annotations

import tempfile
import unittest
import zipfile
from pathlib import Path

from qeval.approval import ApprovalStub
from qeval.catalog import load_catalog
from qeval.dataset import load_quotes
from qeval.drafting import ReplayStubDrafter
from qeval.pipeline import expected_rows, run_quote_flow
from qeval.readers import read_quote_csv, read_xlsx
from tests.helpers import DATASET


class ExportRoundTripTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp(prefix="qeval-export-"))
        cls.catalog = load_catalog(DATASET)
        cls.stub = ReplayStubDrafter.from_files(
            DATASET / "stub_outputs" / "quotes.jsonl",
            DATASET / "stub_outputs" / "proposals.jsonl",
        )
        cls.approval = ApprovalStub(cls.catalog.rules["approval"])

    def _bundle(self, case):
        draft = self.stub.draft_quote(case)
        if not draft.get("line_items"):
            draft = {"id": case["id"], "line_items": case["clarification"]["resolved_line_items"]}
        return run_quote_flow(case, draft, self.catalog, self.approval, self.tmp)

    def test_csv_matches_computation(self):
        for case in load_quotes(DATASET):
            bundle = self._bundle(case)
            rows = read_quote_csv(bundle.csv_path)
            self.assertEqual(len(rows), len(expected_rows(bundle.computation)) + 1, case["id"])
            for row, expected in zip(rows[1:], expected_rows(bundle.computation)):
                self.assertEqual(int(row[1]), expected[0], case["id"])
                self.assertEqual(row[2], expected[1], case["id"])
                self.assertEqual(row[3], expected[2], case["id"])
                self.assertEqual(int(row[4]), expected[3], case["id"])
                self.assertEqual(int(row[5]), expected[4], case["id"])
                self.assertEqual(int(row[6]), expected[5], case["id"])

    def test_xlsx_matches_computation(self):
        for case in load_quotes(DATASET):
            bundle = self._bundle(case)
            with zipfile.ZipFile(bundle.xlsx_path) as archive:
                self.assertIn("xl/workbook.xml", archive.namelist())
            sheets = read_xlsx(bundle.xlsx_path)
            self.assertIn("quote", sheets)
            self.assertIn("summary", sheets)
            for row, expected in zip(sheets["quote"][1:], expected_rows(bundle.computation)):
                got = [int(row[0]), row[1], row[2], int(row[3]), int(row[4]), int(row[5])]
                self.assertEqual(got, expected[:6], case["id"])
            summary = {row[0]: row[1] for row in sheets["summary"][1:]}
            self.assertEqual(summary["total_cents"], bundle.computation.total_cents)
            self.assertEqual(summary["tax_cents"], bundle.computation.tax_cents)

    def test_workbook_opens_in_third_party_reader(self):
        try:
            import openpyxl
        except ImportError:
            self.skipTest("openpyxl is not installed; the exporter has no runtime dependency on it")
        for case in load_quotes(DATASET)[:2]:
            bundle = self._bundle(case)
            workbook = openpyxl.load_workbook(bundle.xlsx_path, data_only=True)
            self.assertEqual(workbook.sheetnames, ["quote", "summary"])
            sheet = workbook["quote"]
            self.assertEqual(sheet.cell(row=4, column=1).value, 3)
            self.assertEqual(sheet.cell(row=2, column=6).value, bundle.computation.lines[0].amount_cents)

    def test_approval_trail_follows_threshold(self):
        small = load_quotes(DATASET)[0]
        big = [case for case in load_quotes(DATASET) if case["id"] == "Q008"][0]
        self.assertGreaterEqual(len(self._bundle(big).approvals), 2)
        self.assertEqual(len(self._bundle(small).approvals), 1)


if __name__ == "__main__":
    unittest.main()
