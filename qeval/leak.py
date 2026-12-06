"""Money leak detection.

A quote draft is written before pricing runs. Any monetary token inside the
narrative text is therefore a leak: either the model guessed a price or it moved
a computed amount back into prose where it can drift out of sync."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Iterable, Sequence


@dataclass(frozen=True)
class Leak:
    case_id: str
    field: str
    match: str
    context: str


MONEY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("currency_prefix", re.compile(r"[\u00a5\uffe5$]\s?\d[\d,]*")),
    ("currency_suffix", re.compile(r"\d[\d,]*(?:\.\d+)?\s*(?:万元|元整|元|分|块)")),
    ("thousands_group", re.compile(r"\d{1,3}(?:,\d{3})+")),
    ("rmb_prefix", re.compile(r"(?i)\bRMB\s?\d[\d,]*")),
)


def find_money_tokens(text: str) -> list[str]:
    """Return every substring that looks like a monetary amount."""
    found: list[str] = []
    for _, pattern in MONEY_PATTERNS:
        found.extend(match.group(0) for match in pattern.finditer(text))
    return found


def scan_text(case_id: str, field: str, text: str) -> list[Leak]:
    leaks: list[Leak] = []
    for _, pattern in MONEY_PATTERNS:
        for match in pattern.finditer(text):
            start = max(0, match.start() - 12)
            end = min(len(text), match.end() + 12)
            leaks.append(
                Leak(
                    case_id=case_id,
                    field=field,
                    match=match.group(0),
                    context=text[start:end],
                )
            )
    return leaks


def detect_quote_leaks(case_id: str, payload: dict) -> list[Leak]:
    leaks: list[Leak] = []
    narrative = payload.get("narrative") or ""
    if isinstance(narrative, str):
        leaks.extend(scan_text(case_id, "narrative", narrative))
    questions = payload.get("open_questions") or []
    if isinstance(questions, list):
        for index, question in enumerate(questions):
            if isinstance(question, str):
                leaks.extend(scan_text(case_id, f"open_questions[{index}]", question))
    return leaks


def count_leaks(leaks: Iterable[Leak]) -> int:
    return sum(1 for _ in leaks)
