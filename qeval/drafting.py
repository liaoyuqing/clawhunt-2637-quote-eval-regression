"""Drafting step: a replaceable, deterministic stub with a documented model seam.

Offline evaluation must not depend on a live model, so the default drafter replays
recorded model outputs from dataset/stub_outputs/. A real model is plugged in by
implementing QuoteDrafter and passing the instance to the evaluator (see README)."""

from __future__ import annotations

import importlib
import json
from pathlib import Path
from typing import Any, Callable, Mapping, Protocol, Sequence


class Drafter(Protocol):
    """The seam a real model adapter implements."""

    def draft_quote(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return a raw quote draft payload for one case."""
        ...

    def draft_proposal(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        """Return a raw proposal draft payload for one company case."""
        ...


class ReplayStubDrafter:
    """Deterministic stub: replays recorded outputs keyed by case id."""

    def __init__(self, quote_payloads: Mapping[str, Mapping[str, Any]], proposal_payloads: Mapping[str, Mapping[str, Any]]):
        self._quotes = dict(quote_payloads)
        self._proposals = dict(proposal_payloads)

    @classmethod
    def from_files(cls, quote_path: Path, proposal_path: Path) -> ReplayStubDrafter:
        return cls(
            _load_jsonl(quote_path),
            _load_jsonl(proposal_path),
        )

    def draft_quote(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        return self._quotes.get(str(case["id"]), {})

    def draft_proposal(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        return self._proposals.get(str(case["id"]), {})


class CallableDrafter:
    """Adapter for any deterministic callable pair; used by tests and by real models."""

    def __init__(
        self,
        quote_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]],
        proposal_fn: Callable[[Mapping[str, Any]], Mapping[str, Any]] | None = None,
    ):
        self._quote_fn = quote_fn
        self._proposal_fn = proposal_fn or (lambda case: {})

    def draft_quote(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        return self._quote_fn(case)

    def draft_proposal(self, case: Mapping[str, Any]) -> Mapping[str, Any]:
        return self._proposal_fn(case)


def _load_jsonl(path: Path) -> dict[str, Mapping[str, Any]]:
    payloads: dict[str, Mapping[str, Any]] = {}
    if not path.exists():
        return payloads
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        row = json.loads(line)
        payloads[str(row["id"])] = row
    return payloads


def load_drafter(spec: str, dataset_dir: Path) -> Drafter:
    """Build a drafter from a CLI spec: 'replay' or 'module:factory'."""
    if spec in ("", "replay"):
        return ReplayStubDrafter.from_files(
            dataset_dir / "stub_outputs" / "quotes.jsonl",
            dataset_dir / "stub_outputs" / "proposals.jsonl",
        )
    if ":" not in spec:
        raise ValueError(f"unsupported drafter spec: {spec}")
    module_name, factory_name = spec.split(":", 1)
    module = importlib.import_module(module_name)
    factory = getattr(module, factory_name)
    return factory(dataset_dir)
