#!/usr/bin/env python3
"""Repository hygiene check: placeholder letters, long hex ids, local endpoints, keys."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]

# Built from parts so this file stays clean under its own rules.
LOCAL = "local" + "host"
LOOPBACK = "127" + ".0" + ".0.1"
KEY_PREFIX = "cph" + "_"
AUTH = "Bear" + "er "

PATTERNS = (
    ("placeholder_letters", re.compile(r"[xX]{3}")),
    ("long_hex_id", re.compile(r"\b[0-9a-f]{40}\b")),
    ("local_endpoint", re.compile(LOCAL + "|" + re.escape(LOOPBACK))),
    ("api_key", re.compile(re.escape(KEY_PREFIX))),
    ("auth_header", re.compile(re.escape(AUTH))),
)

TEXT_SUFFIXES = {".py", ".md", ".json", ".jsonl", ".txt", ".csv", ".toml", ".cfg", ".ini"}


def iter_files(root: Path):
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if ".git" in path.parts or "checks" in path.parts and path.suffix.lower() == ".png":
            continue
        if path == Path(__file__).resolve():
            continue
        if path.suffix.lower() in TEXT_SUFFIXES:
            yield path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="repository hygiene check")
    parser.add_argument("--root", default=str(REPO_ROOT))
    args = parser.parse_args(argv)
    root = Path(args.root)
    total = 0
    for path in iter_files(root):
        text = path.read_text(encoding="utf-8", errors="replace")
        for line_no, line in enumerate(text.splitlines(), start=1):
            for name, pattern in PATTERNS:
                if pattern.search(line):
                    total += 1
                    print(f"{path.relative_to(root)}:{line_no}: {name}: {line.strip()[:80]}")
    print("TOTAL_VIOLATIONS:", total)
    return 1 if total else 0


if __name__ == "__main__":
    raise SystemExit(main())
