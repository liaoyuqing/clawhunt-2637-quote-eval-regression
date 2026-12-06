"""Catalog and price rules: the only place that knows product prices."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Mapping


@dataclass(frozen=True)
class Product:
    code: str
    name: str
    unit: str
    unit_price_cents: int


class Catalog:
    """Immutable product catalog plus the price rule set."""

    def __init__(self, products: Mapping[str, Product], rules: Mapping[str, Any]):
        self._products = dict(products)
        self._rules = dict(rules)

    @property
    def products(self) -> Mapping[str, Product]:
        return self._products

    @property
    def rules(self) -> Mapping[str, Any]:
        return self._rules

    def price_cents(self, code: str) -> int:
        return self._products[code].unit_price_cents

    def contains(self, code: str) -> bool:
        return code in self._products

    def rule(self, rule_id: str) -> dict[str, Any]:
        for item in self._rules["rules"]:
            if item["id"] == rule_id:
                return item
        raise KeyError(f"unknown rule: {rule_id}")


def load_catalog(dataset_dir: Path) -> Catalog:
    products_raw = json.loads((dataset_dir / "catalog.json").read_text(encoding="utf-8"))
    rules_raw = json.loads((dataset_dir / "price_rules.json").read_text(encoding="utf-8"))
    products: dict[str, Product] = {}
    for row in products_raw["products"]:
        products[row["code"]] = Product(
            code=row["code"],
            name=row["name"],
            unit=row["unit"],
            unit_price_cents=int(row["unit_price_cents"]),
        )
    return Catalog(products=products, rules=rules_raw)
