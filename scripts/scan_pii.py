#!/usr/bin/env python3
"""Scan the fictional datasets for phone-number and email shaped strings (AC1)."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

PATTERNS = (
    ("phone_mobile", re.compile(r"(?<!\d)1[3-9]\d{9}(?!\d)")),
    ("phone_grouped", re.compile(r"(?<!\d)(?:\+?86[\s-]?)?1[3-9]\d[\s-]?\d{4}[\s-]?\d{4}(?!\d)")),
    ("phone_landline", re.compile(r"(?<!\d)0\d{2,3}-\d{7,8}(?!\d)")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+")),
)


def scan_text(text: str):
    hits = []
    for line_no, line in enumerate(text.splitlines(), start=1):
        for name, pattern in PATTERNS:
            for match in pattern.finditer(line):
                hits.append({"kind": name, "line": line_no, "match": match.group(0)})
    return hits


def scan_paths(paths):
    results = []
    for path in paths:
        files = [path] if path.is_file() else sorted(p for p in path.rglob("*") if p.is_file())
        for file_path in files:
            if file_path.suffix.lower() not in {".json", ".jsonl", ".md", ".txt", ".csv"}:
                continue
            text = file_path.read_text(encoding="utf-8")
            hits = scan_text(text)
            results.append({"file": str(file_path), "hits": hits, "count": len(hits)})
    return results


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="scan datasets for phone and email patterns")
    parser.add_argument("paths", nargs="*", default=[str(REPO_ROOT / "dataset")])
    parser.add_argument("--json-out", default="")
    args = parser.parse_args(argv)
    targets = [Path(p) for p in (args.paths or [str(REPO_ROOT / "dataset")])]
    results = scan_paths(targets)
    total = sum(item["count"] for item in results)
    for item in results:
        print("%-60s hits=%d" % (item["file"], item["count"]))
        for hit in item["hits"]:
            print("  line %d %s %s" % (hit["line"], hit["kind"], hit["match"]))
    print("TOTAL_HITS: %d" % total)
    if args.json_out:
        Path(args.json_out).write_text(json.dumps({"total": total, "files": results}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
