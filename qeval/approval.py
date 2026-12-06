"""Approval stub: the test double that stands in for the human approval step.

The stub enforces the same contract the real approval service must enforce:
nothing is exported unless the approved total equals the computed total, and a
large total needs two distinct roles. It never invents money."""

from __future__ import annotations

from typing import Any, Mapping, Sequence

from .models import ApprovalRecord, QuoteComputation


class ApprovalRejected(RuntimeError):
    """Raised when the stub refuses to approve a computation."""


class ApprovalStub:
    """Deterministic two-step approval double."""

    def __init__(self, policy: Mapping[str, Any]):
        self._threshold = int(policy["second_approval_threshold_cents"])
        self._roles = [str(role) for role in policy["roles"]]

    def review(self, computation: QuoteComputation) -> Sequence[ApprovalRecord]:
        if computation.total_cents <= 0:
            raise ApprovalRejected(f"{computation.quote_id}: non-positive total")
        exported = sum(line.amount_cents for line in computation.lines if line.row_type != "total")
        if exported != computation.total_cents:
            raise ApprovalRejected(
                f"{computation.quote_id}: exported rows sum {exported} != total {computation.total_cents}"
            )
        roles = self._roles if computation.total_cents >= self._threshold else self._roles[:1]
        return tuple(
            ApprovalRecord(
                role=role,
                decision="approved",
                note=f"total={computation.total_cents}",
            )
            for role in roles
        )
