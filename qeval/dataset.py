"""Dataset loading. Every record is fictional test data; see dataset/README.md."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        rows.append(json.loads(line))
    return rows


def load_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def load_quotes(dataset_dir: Path) -> list[dict[str, Any]]:
    return load_jsonl(dataset_dir / "quotes.jsonl")


def load_proposals(dataset_dir: Path) -> list[dict[str, Any]]:
    return load_jsonl(dataset_dir / "proposals.jsonl")


def load_knowledge_base(dataset_dir: Path) -> dict[str, dict[str, Any]]:
    raw = load_json(dataset_dir / "knowledge_base.json")
    return {str(doc["id"]): doc for doc in raw["documents"]}
