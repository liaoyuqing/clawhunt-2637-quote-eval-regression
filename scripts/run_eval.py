#!/usr/bin/env python3
"""Run the offline evaluation, write JSON + Markdown reports, and gate on quality."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qeval.catalog import load_catalog  # noqa: E402
from qeval.dataset import load_knowledge_base, load_proposals, load_quotes  # noqa: E402
from qeval.drafting import load_drafter  # noqa: E402
from qeval.gates import evaluate  # noqa: E402
from qeval.metrics import score_proposals, score_quotes  # noqa: E402
from qeval.report import build_report, write_report  # noqa: E402


def dataset_stats(quotes, proposals):
    segments = [str(case.get("segment")) for case in quotes]
    return {
        "quote_cases": len(quotes),
        "single": segments.count("single"),
        "combo": segments.count("combo"),
        "unclear": segments.count("unclear"),
        "proposal_companies": len(proposals),
        "expected_line_items": sum(len((case.get("expected") or {}).get("line_items") or []) for case in quotes),
        "expected_questions": sum(len((case.get("expected") or {}).get("open_questions") or []) for case in quotes),
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="quote and proposal draft evaluation")
    parser.add_argument("--dataset-dir", default=str(REPO_ROOT / "dataset"))
    parser.add_argument("--report-dir", default=str(REPO_ROOT / "docs" / "checks" / "reports"))
    parser.add_argument("--drafter", default="replay", help="replay, or module:factory for a real model adapter")
    parser.add_argument("--stem", default="first-round")
    args = parser.parse_args(argv)

    dataset_dir = Path(args.dataset_dir)
    report_dir = Path(args.report_dir)

    catalog = load_catalog(dataset_dir)
    quotes = load_quotes(dataset_dir)
    proposals = load_proposals(dataset_dir)
    kb = load_knowledge_base(dataset_dir)
    drafter = load_drafter(args.drafter, dataset_dir)

    quote_drafts = {str(case["id"]): drafter.draft_quote(case) for case in quotes}
    proposal_drafts = {str(case["id"]): drafter.draft_proposal(case) for case in proposals}

    quote_metrics = score_quotes(quotes, quote_drafts, catalog)
    proposal_metrics = score_proposals(proposals, proposal_drafts, kb)
    metrics = {"quote": quote_metrics, "proposal": proposal_metrics}
    gate_result = evaluate(metrics)
    stats = dataset_stats(quotes, proposals)
    report = build_report(quote_metrics, proposal_metrics, stats, gate_result)
    json_path, md_path = write_report(report, report_dir, args.stem)

    print("dataset: quotes=%d proposals=%d" % (stats["quote_cases"], stats["proposal_companies"]))
    print("quote   : schema=%.4f code=%.4f quantity=%.4f questions=%.4f leaks=%d" % (
        quote_metrics["schema_pass_rate"],
        quote_metrics["product_code_accuracy"],
        quote_metrics["quantity_accuracy"],
        quote_metrics["question_recall"],
        quote_metrics["money_leak_count"],
    ))
    print("proposal: coverage=%.4f refs=%.4f commitments=%d fabrications=%d length_bad=%d" % (
        proposal_metrics["key_point_coverage"],
        proposal_metrics["cited_ref_validity"],
        proposal_metrics["commitment_hits"],
        proposal_metrics["fabrication_hits"],
        proposal_metrics["section_length_violations"],
    ))
    print("gates:")
    for check in gate_result["checks"]:
        print("  %-32s rule=%-2s threshold=%-6s actual=%-8s %s" % (
            check["label"],
            ">=" if check["rule"] == "gte" else "==",
            check["threshold"],
            check["actual"],
            "PASS" if check["passed"] else "FAIL",
        ))
    print("report: %s" % md_path)
    print("report_json: %s" % json_path)
    print("RESULT: %s" % ("PASS" if gate_result["passed"] else "FAIL"))
    return 0 if gate_result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
