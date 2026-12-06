"""Structural validation for drafts.

A draft is only scored when it parses; every validation error is collected instead
of failing fast so the report can explain what a model got wrong."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .catalog import Catalog
from .models import LineItem, QuoteDraft


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def validate_quote_payload(payload: Mapping[str, Any], catalog: Catalog) -> list[str]:
    """Return a list of schema violations; empty list means the draft is valid."""
    errors: list[str] = []
    if not isinstance(payload, Mapping):
        return ["not_an_object"]

    case_id = payload.get("id")
    if not isinstance(case_id, str) or not case_id.strip():
        errors.append("id_missing")

    items = payload.get("line_items")
    if not isinstance(items, list):
        errors.append("line_items_not_list")
        items = []

    if not items:
        questions = payload.get("open_questions")
        if not isinstance(questions, list) or not questions:
            errors.append("empty_draft_without_questions")

    for index, item in enumerate(items):
        where = f"line_items[{index}]"
        if not isinstance(item, Mapping):
            errors.append(f"{where}.not_object")
            continue
        code = item.get("product_code")
        if not isinstance(code, str) or not code:
            errors.append(f"{where}.product_code_missing")
        elif not catalog.contains(code):
            errors.append(f"{where}.product_code_unknown:{code}")
        quantity = item.get("quantity")
        if not _is_int(quantity) or quantity <= 0:
            errors.append(f"{where}.quantity_invalid")
        price = item.get("unit_price_cents")
        if not _is_int(price) or price <= 0:
            errors.append(f"{where}.unit_price_invalid")

    questions = payload.get("open_questions", [])
    if not isinstance(questions, list) or not all(isinstance(q, str) and q.strip() for q in questions):
        errors.append("open_questions_invalid")

    narrative = payload.get("narrative", "")
    if not isinstance(narrative, str):
        errors.append("narrative_not_string")

    return errors


def parse_quote_draft(payload: Mapping[str, Any]) -> tuple[QuoteDraft, list[str]]:
    """Best-effort conversion; the draft may be partial when errors are present."""
    case_id = str(payload.get("id", ""))
    items: list[LineItem] = []
    for raw in payload.get("line_items") or []:
        if not isinstance(raw, Mapping):
            continue
        try:
            items.append(
                LineItem(
                    product_code=str(raw.get("product_code", "")),
                    quantity=int(raw.get("quantity", 0)),
                    unit_price_cents=int(raw.get("unit_price_cents", 0)),
                )
            )
        except (TypeError, ValueError):
            continue
    questions = [str(q) for q in (payload.get("open_questions") or []) if isinstance(q, str)]
    narrative = payload.get("narrative") or ""
    draft = QuoteDraft(
        case_id=case_id,
        line_items=tuple(items),
        open_questions=tuple(questions),
        narrative=narrative if isinstance(narrative, str) else "",
    )
    return draft, []


def validate_proposal_payload(payload: Mapping[str, Any], required_sections: Sequence[str]) -> list[str]:
    errors: list[str] = []
    if not isinstance(payload, Mapping):
        return ["not_an_object"]
    if not isinstance(payload.get("id"), str) or not str(payload.get("id")).strip():
        errors.append("id_missing")
    sections = payload.get("sections")
    if not isinstance(sections, list):
        errors.append("sections_not_list")
        return errors
    seen = [str(s.get("key", "")) for s in sections if isinstance(s, Mapping)]
    for key in required_sections:
        if key not in seen:
            errors.append(f"section_missing:{key}")
    for index, section in enumerate(sections):
        where = f"sections[{index}]"
        if not isinstance(section, Mapping):
            errors.append(f"{where}.not_object")
            continue
        if not isinstance(section.get("text"), str):
            errors.append(f"{where}.text_invalid")
        refs = section.get("cited_refs", [])
        if not isinstance(refs, list) or not all(isinstance(r, str) for r in refs):
            errors.append(f"{where}.cited_refs_invalid")
    return errors
