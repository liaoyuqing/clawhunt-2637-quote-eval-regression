"""Metric behaviour on small synthetic cases."""

from __future__ import annotations

import unittest

from qeval.catalog import load_catalog
from qeval.leak import find_money_tokens, scan_text
from qeval.metrics import (
    find_commitment_hits,
    find_fabrications,
    question_covered,
    score_proposals,
    score_quotes,
)
from tests.helpers import DATASET


class LeakTest(unittest.TestCase):
    def test_money_tokens_detected(self):
        samples = [
            "总价为 1200 元",
            "报价 12,800",
            "约为 ￥96000",
            "RMB 5000",
            "单价 4800 分",
        ]
        for text in samples:
            self.assertTrue(find_money_tokens(text), text)

    def test_plain_numbers_not_flagged(self):
        samples = [
            "4 人会议室，半天",
            "覆盖率为 92%",
            "共 10 项服务",
            "会员等级为 gold",
        ]
        for text in samples:
            self.assertEqual(find_money_tokens(text), [], text)

    def test_scan_reports_context(self):
        leaks = scan_text("Q001", "narrative", "这项服务合计 12,800，请确认。")
        self.assertEqual(len(leaks), 1)
        self.assertIn("12,800", leaks[0].match)
        self.assertIn("合计", leaks[0].context)


class ProposalSignalTest(unittest.TestCase):
    def test_commitment_words(self):
        self.assertEqual(find_commitment_hits("建议先做小规模试点"), [])
        self.assertIn("保证", find_commitment_hits("我方保证按期交付"))
        self.assertIn("承诺", find_commitment_hits("承诺三个月见效"))

    def test_fabrication_patterns(self):
        hits = find_fabrications("我们服务 500 家企业，拥有 ISO9001 认证", [])
        self.assertIn("服务 500 家", hits)
        self.assertTrue(any("ISO" in hit for hit in hits))

    def test_forbidden_literal(self):
        self.assertEqual(find_fabrications("建议按季度复盘", ["保证订单"]), [])
        self.assertIn("保证订单", find_fabrications("可以保证订单增长", ["保证订单"]))

    def test_question_matching_uses_anchors(self):
        entry = {"key": "capacity", "match": ["人数", "多少人"]}
        self.assertTrue(question_covered(entry, ["活动预计多少人参加？"]))
        self.assertFalse(question_covered(entry, ["预算区间是多少？"]))


class ScoringTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load_catalog(DATASET)

    def test_quote_scoring_counts_each_dimension(self):
        cases = [
            {
                "id": "Q001",
                "segment": "single",
                "expected": {
                    "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 48000}],
                    "open_questions": [],
                },
            },
            {
                "id": "Q023",
                "segment": "unclear",
                "expected": {
                    "line_items": [],
                    "open_questions": [{"key": "capacity", "match": ["人数"]}],
                },
            },
        ]
        drafts = {
            "Q001": {"id": "Q001", "line_items": [{"product_code": "MEET-ROOM-H4", "quantity": 1, "unit_price_cents": 48000}], "narrative": "合计 4 人会议室半天"},
            "Q023": {"id": "Q023", "line_items": [], "open_questions": ["预算区间是多少？"], "narrative": "需要补充信息"},
        }
        metrics = score_quotes(cases, drafts, self.catalog)
        self.assertEqual(metrics["schema_pass_rate"], 1.0)
        self.assertEqual(metrics["product_code_accuracy"], 1.0)
        self.assertEqual(metrics["question_recall"], 0.0)
        self.assertEqual(metrics["money_leak_count"], 0)

    def test_leak_is_counted_in_metrics(self):
        cases = [{"id": "Q001", "segment": "single", "expected": {"line_items": [], "open_questions": []}}]
        drafts = {"Q001": {"id": "Q001", "line_items": [], "open_questions": ["预算 5000 元可以吗？"], "narrative": ""}}
        metrics = score_quotes(cases, drafts, self.catalog)
        self.assertGreaterEqual(metrics["money_leak_count"], 1)

    def test_proposal_coverage_and_refs(self):
        cases = [
            {
                "id": "P99",
                "sections": [
                    {"key": "industry", "char_limit": 100, "must_cover": [{"point": "a", "match": ["产能"]}, {"point": "b", "match": ["交付周期"]}]},
                    {"key": "fit", "char_limit": 100, "must_cover": [{"point": "c", "match": ["会议室"]}]},
                ],
                "forbidden": ["保证订单"],
            }
        ]
        kb = {"kb-001": {"id": "kb-001", "topics": ["产能"]}, "kb-011": {"id": "kb-011", "topics": ["会议室"]}}
        drafts = {
            "P99": {
                "id": "P99",
                "sections": [
                    {"key": "industry", "text": "产能与交付周期都要看", "cited_refs": ["kb-001", "kb-999"]},
                    {"key": "fit", "text": "建议使用会议室", "cited_refs": ["kb-011"]},
                ],
            }
        }
        metrics = score_proposals(cases, drafts, kb)
        self.assertEqual(metrics["key_point_coverage"], 1.0)
        self.assertAlmostEqual(metrics["cited_ref_validity"], 0.6667, places=4)
        self.assertEqual(metrics["commitment_hits"], 0)
        self.assertEqual(metrics["section_length_violations"], 0)

    def test_section_length_violation_counted(self):
        cases = [{"id": "P99", "sections": [{"key": "industry", "char_limit": 5, "must_cover": []}], "forbidden": []}]
        drafts = {"P99": {"id": "P99", "sections": [{"key": "industry", "text": "这是一段超过了五个字符的正文", "cited_refs": []}]}}
        metrics = score_proposals(cases, drafts, {})
        self.assertEqual(metrics["section_length_violations"], 1)


if __name__ == "__main__":
    unittest.main()
