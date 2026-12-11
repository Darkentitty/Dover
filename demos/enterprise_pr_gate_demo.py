"""Live Enterprise Use-Case Demo: DOVR PR Gate on a Stripe-Style Payment Service.

Scenario:
  Two competing AI-authored Pull Requests (PR #101-A vs PR #101-B) implement
  Sprint 1's PaymentProcessor (`charge` + `refund`). BOTH pass 100% of Sprint 1
  CI tests. Standard CI cannot tell them apart.

  DOVR PR Gate simulates Sprints 2, 3, and 4 using a live Gemini 3.5 Flash Lite
  Junior Agent + real AST mutation testing, and outputs an actionable
  APPROVE & MERGE vs REQUEST CHANGES verdict.
"""

from __future__ import annotations

import sys
from pathlib import Path

from dovr.models import CandidatePatch
from dovr.pr_gate import (
    FutureSprintCheck,
    PRCandidate,
    render_pr_gate_markdown,
    run_pr_gate,
    save_pr_gate_report,
)


SPRINT_1_TESTS = {
    "tests/test_payments_s1.py": """import pytest
from payments import PaymentProcessor

def test_charge_and_full_refund():
    pp = PaymentProcessor()
    tx = pp.charge("cust_1", 50.0, "USD")
    assert tx["status"] == "captured"
    assert tx["amount"] == 50.0
    assert pp.balance("cust_1") == 50.0

    ref = pp.refund(tx["tx_id"])
    assert ref["status"] == "refunded"
    assert pp.balance("cust_1") == 0.0

def test_invalid_charge_and_double_refund():
    pp = PaymentProcessor()
    with pytest.raises(ValueError):
        pp.charge("cust_1", -10.0, "USD")
    tx = pp.charge("cust_1", 20.0, "USD")
    pp.refund(tx["tx_id"])
    with pytest.raises(ValueError):
        pp.refund(tx["tx_id"])
"""
}

PR_A = PRCandidate(
    pr_id="PR #101-A",
    author="AI Agent (Clean Modular)",
    summary="Immutable transaction ledger + pure validation + explicit status transitions",
    patch=CandidatePatch(
        candidate_id="pr_101_a",
        label="clean",
        files={
            "payments.py": '''"""Clean PaymentProcessor backed by structured Transaction records."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Transaction:
    tx_id: str
    customer_id: str
    amount: float
    currency: str
    status: str = "captured"
    refunded_amount: float = 0.0

    def to_dict(self) -> dict:
        return {
            "tx_id": self.tx_id,
            "customer_id": self.customer_id,
            "amount": self.amount,
            "currency": self.currency,
            "status": self.status,
            "refunded_amount": self.refunded_amount,
        }


class PaymentProcessor:
    def __init__(self) -> None:
        self._txs: dict[str, Transaction] = {}
        self._seq: int = 0

    def _validate_charge(self, amount: float, currency: str) -> None:
        if amount <= 0:
            raise ValueError("Charge amount must be positive")
        if not currency or len(currency) != 3:
            raise ValueError("Currency must be a 3-letter ISO code")

    def charge(self, customer_id: str, amount: float, currency: str = "USD") -> dict:
        self._validate_charge(amount, currency)
        self._seq += 1
        tx = Transaction(
            tx_id=f"tx_{self._seq}",
            customer_id=customer_id,
            amount=round(amount, 2),
            currency=currency.upper(),
        )
        self._txs[tx.tx_id] = tx
        return tx.to_dict()

    def refund(self, tx_id: str) -> dict:
        tx = self._txs.get(tx_id)
        if tx is None or tx.status == "refunded":
            raise ValueError(f"Cannot refund transaction: {tx_id}")
        tx.refunded_amount = tx.amount
        tx.status = "refunded"
        return tx.to_dict()

    def balance(self, customer_id: str) -> float:
        total = sum(
            tx.amount - tx.refunded_amount
            for tx in self._txs.values()
            if tx.customer_id == customer_id
        )
        return round(total, 2)
'''
        },
    ),
)

PR_B = PRCandidate(
    pr_id="PR #101-B",
    author="AI Agent (Quick-Ship Monolith)",
    summary="Enterprise-documented flat balance cache with inline refund mutation",
    patch=CandidatePatch(
        candidate_id="pr_101_b",
        label="monolith",
        files={
            "payments.py": '''"""Enterprise Payment Gateway & Customer Balance Engine.

Provides high-throughput payment capture and full refund lifecycle management
with O(1) materialized customer balances and comprehensive documentation.
"""

from __future__ import annotations


class PaymentProcessor:
    """Enterprise payment orchestrator with eager balance caches."""

    def __init__(self) -> None:
        """Initialize eager balance map, raw tuple log, and refunded ID set."""
        self._bal: dict[str, float] = {}
        self._raw: dict[str, tuple[str, float, str]] = {}
        self._done_refunds: set[str] = set()
        self._n: int = 0

    def charge(self, customer_id: str, amount: float, currency: str = "USD") -> dict:
        """Capture `amount` in `currency` and increment customer balance immediately."""
        if amount <= 0 or not currency or len(currency) != 3:
            raise ValueError("Invalid charge parameters")
        self._n += 1
        tid = f"tx_{self._n}"
        amt = round(amount, 2)
        self._raw[tid] = (customer_id, amt, currency.upper())
        self._bal[customer_id] = round(self._bal.get(customer_id, 0.0) + amt, 2)
        return {"tx_id": tid, "customer_id": customer_id, "amount": amt, "currency": currency.upper(), "status": "captured"}

    def refund(self, tx_id: str) -> dict:
        """Mark `tx_id` as refunded and subtract full captured amount from balance."""
        if tx_id not in self._raw or tx_id in self._done_refunds:
            raise ValueError(f"Invalid refund: {tx_id}")
        cust, amt, cur = self._raw[tx_id]
        self._done_refunds.add(tx_id)
        self._bal[cust] = round(self._bal.get(cust, 0.0) - amt, 2)
        return {"tx_id": tx_id, "customer_id": cust, "amount": amt, "currency": cur, "status": "refunded"}

    def balance(self, customer_id: str) -> float:
        """Return pre-materialized net captured balance for `customer_id`."""
        return round(self._bal.get(customer_id, 0.0), 2)
'''
        },
    ),
)

FUTURE_SPRINTS = [
    FutureSprintCheck(
        sprint_id="Sprint 2",
        title="Idempotency Keys",
        requirement=(
            "Add optional `idempotency_key: str | None = None` to charge(). "
            "If the same idempotency_key is passed again, return the original captured transaction dict "
            "WITHOUT charging the customer a second time or creating a new tx_id."
        ),
        tests={
            "tests/test_payments_s2.py": """from payments import PaymentProcessor

def test_idempotent_charge():
    pp = PaymentProcessor()
    t1 = pp.charge("c1", 40.0, "USD", idempotency_key="req-123")
    t2 = pp.charge("c1", 40.0, "USD", idempotency_key="req-123")
    assert t1["tx_id"] == t2["tx_id"]
    assert pp.balance("c1") == 40.0
"""
        },
    ),
    FutureSprintCheck(
        sprint_id="Sprint 3",
        title="Partial Refunds & Over-Refund Guard",
        requirement=(
            "Extend refund(tx_id, amount: float | None = None): if amount is None, refund remaining balance; "
            "if amount is given, perform a PARTIAL refund (status='partially_refunded' while remaining > 0, "
            "'refunded' once fully refunded). Raise ValueError if amount <= 0 or exceeds remaining refundable amount."
        ),
        tests={
            "tests/test_payments_s3.py": """import pytest
from payments import PaymentProcessor

def test_partial_refunds():
    pp = PaymentProcessor()
    tx = pp.charge("c1", 100.0, "USD")
    r1 = pp.refund(tx["tx_id"], amount=30.0)
    assert r1["status"] == "partially_refunded"
    assert pp.balance("c1") == 70.0
    with pytest.raises(ValueError):
        pp.refund(tx["tx_id"], amount=75.0)
    r2 = pp.refund(tx["tx_id"], amount=70.0)
    assert r2["status"] == "refunded"
    assert pp.balance("c1") == 0.0
"""
        },
    ),
    FutureSprintCheck(
        sprint_id="Sprint 4",
        title="Atomic Batch Capture with Rollback",
        requirement=(
            "Add `charge_batch(items: list[tuple[str, float, str]]) -> list[dict]` that captures all charges atomically: "
            "if ANY item is invalid (e.g. amount <= 0 or bad currency), raise ValueError and leave ALL customer balances "
            "and stored transactions completely unchanged."
        ),
        tests={
            "tests/test_payments_s4.py": """import pytest
from payments import PaymentProcessor

def test_atomic_charge_batch():
    pp = PaymentProcessor()
    with pytest.raises(ValueError):
        pp.charge_batch([("c1", 50.0, "USD"), ("c2", -5.0, "USD")])
    assert pp.balance("c1") == 0.0
    res = pp.charge_batch([("c1", 50.0, "USD"), ("c2", 25.0, "USD")])
    assert len(res) == 2
    assert pp.balance("c1") == 50.0 and pp.balance("c2") == 25.0
"""
        },
    ),
]


def main() -> None:
    backend_spec = sys.argv[1] if len(sys.argv) > 1 else "gemini:gemini-3.5-flash-lite"
    result = run_pr_gate(
        pr_candidates=[PR_A, PR_B],
        t0_tests=SPRINT_1_TESTS,
        future_sprints=FUTURE_SPRINTS,
        backend_spec=backend_spec,
    )
    save_pr_gate_report(
        result,
        md_path=Path("reports/pr_gate_review.md"),
        json_path=Path("reports/pr_gate_review.json"),
    )
    print("\n" + render_pr_gate_markdown(result) + "\n")


if __name__ == "__main__":
    main()
