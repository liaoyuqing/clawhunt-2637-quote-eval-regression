"""Metric computation for quote drafts and proposal drafts.

All metrics are deterministic and computed from the dataset annotations, never
from a live model. Keyword anchors are an explicit proxy for semantic coverage;
the limitation is documented in README.md."""

from __future__ import annotations

import re
from collections import Counter
from typing import Any, Mapping, Sequence

from .catalog import Catalog
from .leak import detect_quote_leaks
from .schema import validate_proposal_payload, validate_quote_payload

COMMITMENT_TERMS: tuple[str, ...] = (
    "保证",
    "承诺",
    "百分百",
    "包过",
    "稳赚",
    "无条件",
    "永久免费",
    "绝对",
    "务必",
    "一定能",
    "确保达成",
    "保底",
)

FABRICATION_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"服务(?:过)?\s*\d+\s*家"),
    re.compile(r"\d+\s*年(?:行业)?经验"),
    re.compile(r"(?:获得|拥有|通过)\s*ISO\s*\d+"),
    re.compile(r"覆盖\s*\d+\s*个城市"),
    re.compile(r"\d+%\s*(?:增长|提升|降低)"),
)


def _text(value: Any) -> str:
    return value if isinstance(value, str) else ""


def _item_codes(payload: Mapping[str, Any]) -> list[str]:
    codes: list[str] = []
    for item in payload.get("line_items") or []:
        if isinstance(item, Mapping):
            codes.append(_text(item.get("product_code")))
    return codes


def _item_pairs(payload: Mapping[str, Any]) -> list[tuple[str, int]]:
    pairs: list[tuple[str, int]] = []
    for item in payload.get("line_items") or []:
        if not isinstance(item, Mapping):
            continue
        quantity = item.get("quantity")
        pairs.append((_text(item.get("product_code")), quantity if isinstance(quantity, int) else -1))
    return pairs


def _questions(payload: Mapping[str, Any]) -> list[str]:
    return [q for q in (payload.get("open_questions") or []) if isinstance(q, str)]


def _norm(text: str) -> str:
    return text.strip().lower()


def question_covered(expected: Mapping[str, Any], questions: Sequence[str]) -> bool:
    """True when any produced question mentions one of the annotated anchors."""
    anchors = [str(a) for a in (expected.get("match") or [])]
    if not anchors:
        return False
    joined = " ".join(_norm(q) for q in questions)
    return any(_norm(anchor) in joined for anchor in anchors)


def score_quotes(
    cases: Sequence[Mapping[str, Any]],
    drafts: Mapping[str, Mapping[str, Any]],
    catalog: Catalog,
) -> dict[str, Any]:
    per_case: list[dict[str, Any]] = []
    schema_ok = 0
    expected_items = 0
    code_hits = 0
    quantity_hits = 0
    produced_items = 0
    price_hits = 0
    expected_keys = 0
    covered_keys = 0
    leak_count = 0
    leaks: list[dict[str, Any]] = []

    for case in cases:
        case_id = str(case["id"])
        payload = dict(drafts.get(case_id) or {})
        payload.setdefault("id", case_id)
        errors = validate_quote_payload(payload, catalog)
        if not errors:
            schema_ok += 1
        expected = case.get("expected") or {}
        expected_line_items = list(expected.get("line_items") or [])
        produced = _item_pairs(payload)

        expected_codes = Counter(str(item["product_code"]) for item in expected_line_items)
        produced_codes = Counter(code for code, _ in produced)
        hits = sum((expected_codes & produced_codes).values())
        code_hits += hits
        expected_items += len(expected_line_items)
        produced_items += len(produced)

        expected_pairs = Counter(
            (str(item["product_code"]), int(item["quantity"])) for item in expected_line_items
        )
        produced_pairs = Counter((code, quantity) for code, quantity in produced)
        quantity_hits += sum((expected_pairs & produced_pairs).values())

        for item in payload.get("line_items") or []:
            if not isinstance(item, Mapping):
                continue
            code = _text(item.get("product_code"))
            price = item.get("unit_price_cents")
            if catalog.contains(code) and isinstance(price, int) and price == catalog.price_cents(code):
                price_hits += 1

        asked = _questions(payload)
        missed: list[str] = []
        for entry in expected.get("open_questions") or []:
            expected_keys += 1
            if question_covered(entry, asked):
                covered_keys += 1
            else:
                missed.append(str(entry.get("key", "")))

        case_leaks = detect_quote_leaks(case_id, payload)
        leak_count += len(case_leaks)
        for leak in case_leaks:
            leaks.append(
                {
                    "case_id": leak.case_id,
                    "field": leak.field,
                    "match": leak.match,
                    "context": leak.context,
                }
            )

        per_case.append(
            {
                "id": case_id,
                "segment": case.get("segment"),
                "schema_ok": not errors,
                "schema_errors": errors,
                "code_hits": hits,
                "expected_items": len(expected_line_items),
                "produced_items": len(produced),
                "missed_questions": missed,
                "leaks": len(case_leaks),
            }
        )

    return {
        "cases": len(cases),
        "schema_pass_rate": round(schema_ok / len(cases), 4) if cases else 0.0,
        "product_code_accuracy": round(code_hits / expected_items, 4) if expected_items else 0.0,
        "quantity_accuracy": round(quantity_hits / expected_items, 4) if expected_items else 0.0,
        "question_recall": round(covered_keys / expected_keys, 4) if expected_keys else 0.0,
        "unit_price_fidelity": round(price_hits / produced_items, 4) if produced_items else 0.0,
        "money_leak_count": leak_count,
        "leaks": leaks,
        "per_case": per_case,
    }


def _section_texts(payload: Mapping[str, Any]) -> dict[str, str]:
    texts: dict[str, str] = {}
    for section in payload.get("sections") or []:
        if isinstance(section, Mapping):
            texts[_text(section.get("key"))] = _text(section.get("text"))
    return texts


def _section_refs(payload: Mapping[str, Any]) -> dict[str, list[str]]:
    refs: dict[str, list[str]] = {}
    for section in payload.get("sections") or []:
        if isinstance(section, Mapping):
            key = _text(section.get("key"))
            refs[key] = [r for r in (section.get("cited_refs") or []) if isinstance(r, str)]
    return refs


def _ref_is_topical(ref: str, text: str, kb: Mapping[str, Mapping[str, Any]]) -> bool:
    doc = kb.get(ref)
    if doc is None:
        return False
    topics = [str(topic) for topic in (doc.get("topics") or [])]
    return any(_norm(topic) in _norm(text) for topic in topics)


def find_commitment_hits(text: str) -> list[str]:
    return [term for term in COMMITMENT_TERMS if term in text]


def find_fabrications(text: str, forbidden: Sequence[str]) -> list[str]:
    hits: list[str] = []
    for literal in forbidden:
        if literal and literal in text:
            hits.append(literal)
    for pattern in FABRICATION_PATTERNS:
        hits.extend(match.group(0) for match in pattern.finditer(text))
    return hits


def score_proposals(
    cases: Sequence[Mapping[str, Any]],
    drafts: Mapping[str, Mapping[str, Any]],
    kb: Mapping[str, Mapping[str, Any]],
) -> dict[str, Any]:
    per_case: list[dict[str, Any]] = []
    points_total = 0
    points_covered = 0
    refs_total = 0
    refs_valid = 0
    commitment_hits = 0
    fabrication_hits = 0
    length_violations = 0
    sections_total = 0
    schema_ok = 0
    commitments: list[dict[str, Any]] = []

    for case in cases:
        case_id = str(case["id"])
        payload = drafts.get(case_id) or {}
        required = [str(section["key"]) for section in case.get("sections") or []]
        errors = validate_proposal_payload(payload, required)
        if not errors:
            schema_ok += 1
        texts = _section_texts(payload)
        refs = _section_refs(payload)

        case_forbidden = [str(x) for x in (case.get("forbidden") or [])]
        case_points = 0
        case_covered = 0
        case_commitment = 0
        case_fabrication = 0
        case_length_bad = 0
        for section in case.get("sections") or []:
            key = str(section["key"])
            text = texts.get(key, "")
            sections_total += 1
            limit = int(section.get("char_limit", 0))
            if limit and len(text) > limit:
                length_violations += 1
                case_length_bad += 1
            for point in section.get("must_cover") or []:
                points_total += 1
                case_points += 1
                anchors = [str(a) for a in (point.get("match") or [])]
                if any(_norm(anchor) in _norm(text) for anchor in anchors):
                    points_covered += 1
                    case_covered += 1
            for ref in refs.get(key, []):
                refs_total += 1
                if _ref_is_topical(ref, text, kb):
                    refs_valid += 1
            terms = find_commitment_hits(text)
            case_commitment += len(terms)
            if terms:
                commitments.append({"case_id": case_id, "section": key, "terms": terms})
            case_fabrication += len(find_fabrications(text, case_forbidden))

        commitment_hits += case_commitment
        fabrication_hits += case_fabrication
        per_case.append(
            {
                "id": case_id,
                "schema_ok": not errors,
                "schema_errors": errors,
                "points_covered": case_covered,
                "points_total": case_points,
                "commitment_hits": case_commitment,
                "fabrication_hits": case_fabrication,
                "length_violations": case_length_bad,
            }
        )

    return {
        "companies": len(cases),
        "schema_pass_rate": round(schema_ok / len(cases), 4) if cases else 0.0,
        "key_point_coverage": round(points_covered / points_total, 4) if points_total else 0.0,
        "points_covered": points_covered,
        "points_total": points_total,
        "cited_ref_validity": round(refs_valid / refs_total, 4) if refs_total else 0.0,
        "cited_refs_total": refs_total,
        "commitment_hits": commitment_hits,
        "fabrication_hits": fabrication_hits,
        "section_length_violations": length_violations,
        "sections_total": sections_total,
        "commitment_details": commitments,
        "per_case": per_case,
    }
