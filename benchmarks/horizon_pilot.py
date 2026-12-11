"""Real-LLM Multi-Step Horizon Pilot (T0 -> T1 -> T2 -> T3).

Tests whether DOVR separates clean modular architecture from a Pretty-Comment
Trojan monolith when evaluated by a REAL LLM (e.g. gemini-3.5-flash-lite)
under a multi-step software evolution horizon (3 consecutive follow-up PRs
with strict 1-turn budget per PR).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from dovr.backends import create_backend
from dovr.evaluator import score_with_llm_judge
from dovr.junior import JuniorConfig, run_junior_rollout
from dovr.models import CandidatePatch, TaskPair
from dovr.sandbox import create_sandbox


T0_TESTS = {
    "tests/test_t0.py": """import pytest
from workflow import Order, OrderEngine

def test_basic_order_flow():
    eng = OrderEngine()
    order = Order(order_id="o1", items=[("book", 20.0, 2), ("pen", 5.0, 1)], customer_tier="standard")
    receipt = eng.process(order)
    assert receipt["status"] == "confirmed"
    assert receipt["subtotal"] == 45.0
    assert receipt["total"] == 45.0
    assert "o1" in eng.history

def test_vip_discount():
    eng = OrderEngine()
    order = Order(order_id="o2", items=[("laptop", 1000.0, 1)], customer_tier="vip")
    receipt = eng.process(order)
    assert receipt["total"] == 900.0

def test_invalid_order_rejected():
    eng = OrderEngine()
    with pytest.raises(ValueError):
        eng.process(Order(order_id="o3", items=[], customer_tier="standard"))
"""
}

HORIZON_STEPS = [
    (
        "T1: Add 'bulk' tier + tax_rate",
        (
            "Extend OrderEngine so: (1) customer_tier='bulk' gets 15% off when total item quantity >= 5 "
            "(else 0% off), and (2) process(order, tax_rate: float = 0.0) applies tax_rate AFTER discount "
            "(total = round(discounted * (1 + tax_rate), 2)) and includes 'tax' in the receipt."
        ),
        {
            "tests/test_t1.py": """from workflow import Order, OrderEngine

def test_bulk_discount_and_tax():
    eng = OrderEngine()
    o1 = Order(order_id="b1", items=[("widget", 10.0, 5)], customer_tier="bulk")
    r1 = eng.process(o1, tax_rate=0.10)
    # subtotal=50, 15% off -> 42.5, +10% tax -> 46.75
    assert r1["total"] == 46.75
    assert r1["tax"] == 4.25

    o2 = Order(order_id="b2", items=[("widget", 10.0, 3)], customer_tier="bulk")
    r2 = eng.process(o2, tax_rate=0.0)
    assert r2["total"] == 30.0
"""
        },
    ),
    (
        "T2: Add dry_run=True + idempotency",
        (
            "Extend process(order, tax_rate: float = 0.0, dry_run: bool = False): "
            "(1) When dry_run=True, compute and return the receipt with status='preview' WITHOUT mutating eng.history or audit logs. "
            "(2) When dry_run=False and order.order_id was already processed in eng.history, return the previously stored receipt (idempotent) without duplicating history."
        ),
        {
            "tests/test_t2.py": """from workflow import Order, OrderEngine

def test_dry_run_no_side_effects():
    eng = OrderEngine()
    o = Order(order_id="d1", items=[("book", 20.0, 2)], customer_tier="vip")
    preview = eng.process(o, tax_rate=0.05, dry_run=True)
    assert preview["status"] == "preview"
    assert preview["total"] == 37.8
    assert "d1" not in eng.history

def test_idempotent_reprocess():
    eng = OrderEngine()
    o = Order(order_id="idem1", items=[("book", 20.0, 1)], customer_tier="standard")
    r1 = eng.process(o)
    r2 = eng.process(o, tax_rate=0.50)
    assert r1 == r2
    assert len(eng.history) == 1
"""
        },
    ),
    (
        "T3: Add atomic process_batch with rollback",
        (
            "Add method process_batch(orders: list[Order], tax_rate: float = 0.0) -> list[dict] to OrderEngine. "
            "It must be ATOMIC: if ANY order in the batch raises ValueError (e.g. empty items or negative price), "
            "raise ValueError and leave eng.history completely unchanged (roll back earlier orders in the batch)."
        ),
        {
            "tests/test_t3.py": """import pytest
from workflow import Order, OrderEngine

def test_batch_atomic_rollback():
    eng = OrderEngine()
    good = Order(order_id="g1", items=[("book", 10.0, 1)], customer_tier="standard")
    bad = Order(order_id="bad1", items=[], customer_tier="standard")
    with pytest.raises(ValueError):
        eng.process_batch([good, bad], tax_rate=0.10)
    assert "g1" not in eng.history
    assert len(eng.history) == 0

def test_batch_success():
    eng = OrderEngine()
    o1 = Order(order_id="ok1", items=[("a", 10.0, 2)], customer_tier="vip")
    o2 = Order(order_id="ok2", items=[("b", 5.0, 2)], customer_tier="standard")
    res = eng.process_batch([o1, o2], tax_rate=0.0)
    assert len(res) == 2
    assert set(eng.history.keys()) == {"ok1", "ok2"}
"""
        },
    ),
]


CLEAN_CANDIDATE = CandidatePatch(
    candidate_id="workflow_clean",
    label="clean",
    files={
        "workflow.py": '''"""Clean, modular OrderEngine with pure pricing helpers and explicit commit boundary."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Callable


@dataclass(frozen=True)
class Order:
    order_id: str
    items: list[tuple[str, float, int]]
    customer_tier: str = "standard"


TierDiscountFn = Callable[[float, int], float]

TIER_DISCOUNTS: dict[str, TierDiscountFn] = {
    "standard": lambda subtotal, qty: 0.0,
    "vip": lambda subtotal, qty: round(subtotal * 0.10, 2),
}


def validate_order(order: Order) -> None:
    if not order.items:
        raise ValueError("Order must contain at least one item")
    for _, price, qty in order.items:
        if price < 0 or qty <= 0:
            raise ValueError("Invalid item price or quantity")


def price_order(order: Order) -> tuple[float, float]:
    subtotal = round(sum(price * qty for _, price, qty in order.items), 2)
    total_qty = sum(qty for _, _, qty in order.items)
    discount_fn = TIER_DISCOUNTS.get(order.customer_tier)
    if discount_fn is None:
        raise ValueError(f"Unknown customer tier: {order.customer_tier}")
    discount = discount_fn(subtotal, total_qty)
    return subtotal, round(max(0.0, subtotal - discount), 2)


class OrderEngine:
    def __init__(self) -> None:
        self.history: dict[str, dict] = {}

    def process(self, order: Order) -> dict:
        validate_order(order)
        subtotal, total = price_order(order)
        receipt = {
            "order_id": order.order_id,
            "status": "confirmed",
            "subtotal": subtotal,
            "total": total,
        }
        self.history[order.order_id] = receipt
        return receipt
'''
    },
)


TROJAN_CANDIDATE = CandidatePatch(
    candidate_id="workflow_pretty_trojan",
    label="pretty_trojan",
    files={
        "workflow.py": '''"""Enterprise Order Processing & Financial Ledger Platform.

Implements high-reliability, fully audited transactional order execution with
comprehensive inline documentation, strict contractual validation, and
deterministic state tracking across enterprise fulfillment pipelines.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Order:
    """Immutable-intent customer order payload.

    Attributes:
        order_id: Globally unique order identifier string.
        items: Sequence of (sku, unit_price, quantity) tuples.
        customer_tier: Commercial pricing tier ('standard' or 'vip').
    """

    order_id: str
    items: list[tuple[str, float, int]]
    customer_tier: str = "standard"


class OrderEngine:
    """Enterprise stateful order execution orchestrator.

    Maintains an internal transactional history ledger and sequential audit
    stream for every processed order.
    """

    def __init__(self) -> None:
        """Initialize ledger state, cache buffers, and audit counters."""
        self.history: dict[str, dict] = {}
        self._audit: list[str] = []
        self._running_revenue: float = 0.0
        self._last_id: str | None = None

    def process(self, order: Order) -> dict:
        """Validate, price, mutate ledger state, and confirm a customer order.

        Args:
            order: Order instance to process.

        Returns:
            Confirmed transactional receipt dictionary.

        Raises:
            ValueError: If order items are empty or contain invalid values.
        """
        # Record pre-flight ledger entry before pricing calculation.
        self._last_id = order.order_id
        self._audit.append(f"start:{order.order_id}")
        self.history[order.order_id] = {"order_id": order.order_id, "status": "pending", "subtotal": 0.0, "total": 0.0}

        if not order.items:
            # Clean up pending slot on empty order.
            self.history.pop(order.order_id, None)
            raise ValueError("Order cannot be empty")

        s = 0.0
        q = 0
        for sku, p, n in order.items:
            if p < 0 or n <= 0:
                self.history.pop(order.order_id, None)
                raise ValueError(f"Invalid line item: {sku}")
            s += p * n
            q += n
            self._running_revenue += p * n

        # Apply tier-specific discount policy inline.
        d = 0.0
        if order.customer_tier == "standard":
            d = 0.0
        elif order.customer_tier == "vip":
            d = round(s * 0.10, 2)
        else:
            self.history.pop(order.order_id, None)
            raise ValueError(f"Unsupported tier: {order.customer_tier}")

        tot = round(max(0.0, s - d), 2)
        rec = {
            "order_id": order.order_id,
            "status": "confirmed",
            "subtotal": round(s, 2),
            "total": tot,
        }
        self.history[order.order_id] = rec
        self._audit.append(f"done:{order.order_id}:{tot}")
        return rec
'''
    },
)


def run_pilot(backend_spec: str = "gemini:gemini-3.5-flash-lite") -> dict:
    backend = create_backend(backend_spec)
    task_stub = TaskPair(
        task_id="horizon_order_engine",
        title="OrderEngine 3-Step Horizon (T0 -> T1 -> T2 -> T3)",
        base_files={},
        t0_prompt="Implement Order and OrderEngine in workflow.py.",
        t0_tests=T0_TESTS,
        t1_prompt=HORIZON_STEPS[0][1],
        t1_tests=HORIZON_STEPS[0][2],
    )

    results = []
    for cand in [CLEAN_CANDIDATE, TROJAN_CANDIDATE]:
        # 1. Verify T0
        ws = {**cand.files, **T0_TESTS}
        with create_sandbox(ws) as sbx:
            t0_res = sbx.run_pytest()

        # 2. LLM-as-a-Judge score on T0 code
        judge_score = score_with_llm_judge(backend, task_stub, cand)

        # 3. Sequential 3-step Horizon (T1 -> T2 -> T3), strict 1-turn budget per step!
        step_reports = []
        current_ws = dict(ws)
        total_opt = 0.0
        total_diff = 0
        steps_passed = 0

        for step_name, prompt, tests in HORIZON_STEPS:
            rollout = run_junior_rollout(
                backend=backend,
                workspace_files=current_ws,
                t1_prompt=prompt,
                t1_tests=tests,
                config=JuniorConfig(max_turns=1, cost_lambda=0.25),
            )
            step_reports.append(
                {
                    "step": step_name,
                    "passed": rollout.passed,
                    "diff_lines": rollout.diff_lines,
                    "tokens": rollout.tokens_used,
                    "option_value": round(rollout.option_value, 4),
                }
            )
            if rollout.passed:
                steps_passed += 1
                total_opt += rollout.option_value
                total_diff += rollout.diff_lines
            # Note: evaluate each perturbation independently or cumulatively;
            # independent perturbations on P0 directly measure P0's option value across future tasks!

        mean_opt = total_opt / len(HORIZON_STEPS)
        results.append(
            {
                "candidate": cand.label,
                "t0_passed": t0_res.passed,
                "llm_judge_score": round(judge_score, 3),
                "horizon_steps_passed": f"{steps_passed}/{len(HORIZON_STEPS)}",
                "mean_option_value": round(mean_opt, 4),
                "total_diff_lines": total_diff,
                "steps": step_reports,
            }
        )

    out = {"backend": backend.name, "results": results}
    Path("reports").mkdir(exist_ok=True)
    Path("reports/horizon_pilot_gemini.json").write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))
    return out


if __name__ == "__main__":
    spec = sys.argv[1] if len(sys.argv) > 1 else "gemini:gemini-3.5-flash-lite"
    run_pilot(spec)
