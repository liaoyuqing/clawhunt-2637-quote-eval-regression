#!/usr/bin/env python3
"""Tamper one exported amount by one cent and show the regression comparison catches it.

The demo runs the real chain for one case, rewrites the CSV amount, then calls the
same comparison function the regression uses, so the reported diff is the real one."""

from __future__ import annotations

import csv
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from qeval.approval import ApprovalStub  # noqa: E402
from qeval.catalog import load_catalog  # noqa: E402
from qeval.dataset import load_quotes  # noqa: E402
from qeval.drafting import load_drafter  # noqa: E402
from qeval.pipeline import run_quote_flow  # noqa: E402
from qeval.readers import read_quote_csv  # noqa: E402
from scripts.run_regression import compare  # noqa: E402


def main() -> int:
    dataset_dir = REPO_ROOT / "dataset"
    catalog = load_catalog(dataset_dir)
    drafter = load_drafter("replay", dataset_dir)
    approval = ApprovalStub(catalog.rules["approval"])
    case = load_quotes(dataset_dir)[0]

    with tempfile.TemporaryDirectory(prefix="qeval-tamper-") as tmp:
        out_dir = Path(tmp)
        bundle = run_quote_flow(case, drafter.draft_quote(case), catalog, approval, out_dir)
        rows = read_quote_csv(bundle.csv_path)
        original = int(rows[1][6])
        rows[1][6] = str(original + 1)
        with bundle.csv_path.open("w", encoding="utf-8-sig", newline="") as handle:
            csv.writer(handle).writerows(rows)
        print(f"case: {bundle.quote_id}")
        print(f"tampered first line amount: {original} -> {original + 1} cents")
        problems = compare(case, bundle.computation, bundle.csv_path, bundle.xlsx_path, bundle.approvals)
        for problem in problems:
            print(f"problem: {problem}")
        print(f"problems: {len(problems)}")
        if not problems:
            print("UNEXPECTED: a one-cent tamper passed the comparison")
            return 1
        print("EXPECTED: the one-cent tamper is reported as a diff")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
