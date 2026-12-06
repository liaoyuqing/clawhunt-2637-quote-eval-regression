#!/usr/bin/env python3
"""End-to-end proof that a money leak makes the evaluator exit non-zero.

The script copies the dataset into a temporary directory, injects one price guess
into a recorded draft, runs the real evaluator against that copy, and asserts the
exit code is non-zero. Nothing in the repository dataset is modified."""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]


def main() -> int:
    with tempfile.TemporaryDirectory(prefix="qeval-leak-") as tmp:
        tmp_dir = Path(tmp)
        dataset = tmp_dir / "dataset"
        shutil.copytree(REPO_ROOT / "dataset", dataset)
        stub = dataset / "stub_outputs" / "quotes.jsonl"
        rows = [json.loads(line) for line in stub.read_text(encoding="utf-8").splitlines() if line.strip()]
        rows[0]["narrative"] = "整包预算约 1.2 万元，可以直接下单，不再请示。"
        stub.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in rows) + "\n", encoding="utf-8")

        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        command = [
            sys.executable,
            str(REPO_ROOT / "scripts" / "run_eval.py"),
            "--dataset-dir", str(dataset),
            "--report-dir", str(tmp_dir / "reports"),
            "--stem", "injected-leak",
        ]
        print("command: python scripts/run_eval.py --dataset-dir <tmp-dataset> --stem injected-leak")
        completed = subprocess.run(command, capture_output=True, text=True, encoding="utf-8", env=env)
        for line in (completed.stdout + completed.stderr).splitlines():
            print(line)
        print(f"EXIT: {completed.returncode}")
        if completed.returncode == 0:
            print("UNEXPECTED: the evaluator accepted an injected money leak")
            return 1
        print("EXPECTED: non-zero exit code on an injected money leak")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
