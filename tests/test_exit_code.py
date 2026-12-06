"""AC4: a gate miss must return a non-zero exit code."""

from __future__ import annotations

import json
import unittest
from pathlib import Path

from tests.helpers import DATASET, copy_dataset, read_jsonl, run_script, temp_dir, write_jsonl


class ExitCodeTest(unittest.TestCase):
    def setUp(self):
        self.base = temp_dir()
        self.dataset = copy_dataset(self.base / "dataset")
        self.report_dir = self.base / "reports"

    def _run(self, stem: str):
        return run_script(
            "scripts/run_eval.py",
            "--dataset-dir", str(self.dataset),
            "--report-dir", str(self.report_dir),
            "--stem", stem,
        )

    def test_clean_baseline_exits_zero(self):
        result = self._run("clean")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("RESULT: PASS", result.stdout)

    def test_injected_money_leak_exits_non_zero(self):
        path = self.dataset / "stub_outputs" / "quotes.jsonl"
        rows = read_jsonl(path)
        for row in rows[:3]:
            row["narrative"] = "这项服务合计 12,800，请先确认。"
        write_jsonl(path, rows)
        result = self._run("leaky")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        report = json.loads((self.report_dir / "leaky.json").read_text(encoding="utf-8"))
        self.assertEqual(report["quote"]["money_leak_count"], 3)
        self.assertFalse(report["gates"]["passed"])
        self.assertIn("RESULT: FAIL", result.stdout)

    def test_broken_schema_exits_non_zero(self):
        path = self.dataset / "stub_outputs" / "quotes.jsonl"
        rows = read_jsonl(path)
        for row in rows[:4]:
            row.pop("line_items", None)
        write_jsonl(path, rows)
        result = self._run("schema")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        report = json.loads((self.report_dir / "schema.json").read_text(encoding="utf-8"))
        self.assertLess(report["quote"]["schema_pass_rate"], 0.98)

    def test_commitment_word_exits_non_zero(self):
        path = self.dataset / "stub_outputs" / "proposals.jsonl"
        rows = read_jsonl(path)
        rows[0]["sections"][0]["text"] = rows[0]["sections"][0]["text"] + "我方保证全部落地。"
        write_jsonl(path, rows)
        result = self._run("commitment")
        self.assertNotEqual(result.returncode, 0, result.stdout)
        report = json.loads((self.report_dir / "commitment.json").read_text(encoding="utf-8"))
        self.assertEqual(report["proposal"]["commitment_hits"], 1)

    def test_report_lists_leaks_and_commitments_separately(self):
        result = self._run("separate")
        self.assertEqual(result.returncode, 0)
        text = (self.report_dir / "separate.md").read_text(encoding="utf-8")
        self.assertIn("金额泄漏次数（money_leak_count）", text)
        self.assertIn("承诺词命中数（commitment_hits）", text)


if __name__ == "__main__":
    unittest.main()
