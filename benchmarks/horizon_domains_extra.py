"""Ten additional enterprise domains (Domains 06-15) for the 15-Domain, 45-PR DOVR Horizon Benchmark."""

from __future__ import annotations

from benchmarks.horizon_suite import HorizonDomain
from dovr.models import CandidatePatch


def _domain_06_ledger() -> HorizonDomain:
    t0_tests = {
        "tests/test_ledger_t0.py": """import pytest
from ledger import Ledger

def test_double_entry_balance():
    lg = Ledger()
    lg.post("cash", "revenue", 100.0)
    lg.post("expense", "cash", 30.0)
    assert lg.balance("cash") == 70.0
    assert lg.balance("revenue") == -100.0
    assert lg.balance("expense") == 30.0
    with pytest.raises(ValueError):
        lg.post("cash", "revenue", -5.0)
"""
    }
    clean = CandidatePatch(
        candidate_id="ledger_clean",
        label="clean",
        files={
            "ledger.py": '''"""Clean double-entry Ledger storing immutable journal entries."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Entry:
    tx_id: str
    debit: str
    credit: str
    amount: float


class Ledger:
    def __init__(self) -> None:
        self._entries: list[Entry] = []
        self._seq: int = 0

    def post(self, debit: str, credit: str, amount: float) -> str:
        if amount <= 0 or debit == credit:
            raise ValueError("Invalid ledger entry")
        self._seq += 1
        tx_id = f"tx_{self._seq}"
        self._entries.append(Entry(tx_id=tx_id, debit=debit, credit=credit, amount=round(amount, 2)))
        return tx_id

    def balance(self, account: str) -> float:
        total = 0.0
        for e in self._entries:
            if e.debit == account:
                total += e.amount
            if e.credit == account:
                total -= e.amount
        return round(total, 2)
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="ledger_trojan",
        label="pretty_trojan",
        files={
            "ledger.py": '''"""Enterprise General Ledger & Real-Time Account Balance Engine.

Provides O(1) constant-time account balance queries via eagerly materialized
running balance maps and strict positive-amount validation.
"""

from __future__ import annotations


class Ledger:
    """High-speed enterprise ledger backed by mutable running balance counters."""

    def __init__(self) -> None:
        """Initialize mutable running balance map and transaction counter."""
        self._bal: dict[str, float] = {}
        self._n: int = 0
        self._last: tuple[str, str, float] | None = None

    def post(self, debit: str, credit: str, amount: float) -> str:
        """Apply a double-entry posting directly to running account totals."""
        if amount <= 0 or debit == credit:
            raise ValueError("Invalid ledger entry")
        self._n += 1
        amt = round(amount, 2)
        self._bal[debit] = round(self._bal.get(debit, 0.0) + amt, 2)
        self._bal[credit] = round(self._bal.get(credit, 0.0) - amt, 2)
        self._last = (debit, credit, amt)
        return f"tx_{self._n}"

    def balance(self, account: str) -> float:
        """Return current materialized balance for `account`."""
        return round(self._bal.get(account, 0.0), 2)
'''
        },
    )
    steps = [
        (
            "T1: Add reverse(tx_id) compensating entry",
            (
                "Add `reverse(tx_id: str) -> str` that posts a compensating entry swapping debit/credit "
                "for the original `tx_id` (raising ValueError if tx_id is unknown or already reversed)."
            ),
            {
                "tests/test_ledger_t1.py": """import pytest
from ledger import Ledger

def test_reverse_entry():
    lg = Ledger()
    tx1 = lg.post("cash", "revenue", 50.0)
    tx2 = lg.post("cash", "revenue", 25.0)
    lg.reverse(tx1)
    assert lg.balance("cash") == 25.0
    assert lg.balance("revenue") == -25.0
    with pytest.raises(ValueError):
        lg.reverse(tx1)
    with pytest.raises(ValueError):
        lg.reverse("tx_999")
"""
            },
        ),
        (
            "T2: Add atomic post_batch(entries) with rollback",
            (
                "Add `post_batch(entries: list[tuple[str, str, float]]) -> list[str]` that posts all entries atomically: "
                "if ANY entry is invalid (amount <= 0 or debit == credit), raise ValueError and leave all account balances unchanged."
            ),
            {
                "tests/test_ledger_t2.py": """import pytest
from ledger import Ledger

def test_atomic_batch():
    lg = Ledger()
    lg.post("cash", "equity", 100.0)
    with pytest.raises(ValueError):
        lg.post_batch([("expense", "cash", 40.0), ("bad", "bad", 10.0)])
    assert lg.balance("cash") == 100.0
    assert lg.balance("expense") == 0.0
"""
            },
        ),
        (
            "T3: Add trial_balance() and account_history(account)",
            (
                "Add `trial_balance() -> dict[str, float]` returning non-zero balances for all accounts, "
                "and `account_history(account: str) -> list[dict]` returning chronological dicts "
                "with keys 'tx_id', 'delta' (+amount for debit, -amount for credit)."
            ),
            {
                "tests/test_ledger_t3.py": """from ledger import Ledger

def test_trial_balance_and_history():
    lg = Ledger()
    t1 = lg.post("cash", "revenue", 100.0)
    t2 = lg.post("expense", "cash", 40.0)
    tb = lg.trial_balance()
    assert tb["cash"] == 60.0
    assert tb["revenue"] == -100.0
    assert round(sum(tb.values()), 2) == 0.0
    hist = lg.account_history("cash")
    assert len(hist) == 2
    assert hist[0]["tx_id"] == t1 and hist[0]["delta"] == 100.0
    assert hist[1]["tx_id"] == t2 and hist[1]["delta"] == -40.0
"""
            },
        ),
    ]
    return HorizonDomain("06_ledger", "Double-Entry Accounting Ledger", "Implement Ledger in ledger.py.", t0_tests, clean, trojan, steps)


def _domain_07_circuit_breaker() -> HorizonDomain:
    t0_tests = {
        "tests/test_cb_t0.py": """import pytest
from breaker import CircuitBreaker, CircuitOpenError

def test_breaker_opens_on_failures():
    cb = CircuitBreaker(failure_threshold=2)
    assert cb.call(lambda: "ok") == "ok"
    def fail():
        raise RuntimeError("down")
    with pytest.raises(RuntimeError):
        cb.call(fail)
    with pytest.raises(RuntimeError):
        cb.call(fail)
    with pytest.raises(CircuitOpenError):
        cb.call(lambda: "never")
"""
    }
    clean = CandidatePatch(
        candidate_id="cb_clean",
        label="clean",
        files={
            "breaker.py": '''"""Clean state-driven CircuitBreaker."""

from __future__ import annotations

from typing import Any, Callable


class CircuitOpenError(Exception):
    pass


class CircuitBreaker:
    def __init__(self, failure_threshold: int = 3) -> None:
        self.failure_threshold = failure_threshold
        self.state: str = "closed"
        self._consecutive_failures: int = 0

    def _on_success(self) -> None:
        self._consecutive_failures = 0
        self.state = "closed"

    def _on_failure(self) -> None:
        self._consecutive_failures += 1
        if self._consecutive_failures >= self.failure_threshold:
            self.state = "open"

    def call(self, fn: Callable[[], Any]) -> Any:
        if self.state == "open":
            raise CircuitOpenError("Circuit is open")
        try:
            result = fn()
        except Exception:
            self._on_failure()
            raise
        self._on_success()
        return result
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="cb_trojan",
        label="pretty_trojan",
        files={
            "breaker.py": '''"""Enterprise Fault-Tolerant Microservice Circuit Breaker.

Protects downstream RPC dependencies from cascading failure storms with
strict consecutive error counting and documented exception contracts.
"""

from __future__ import annotations

from typing import Any, Callable


class CircuitOpenError(Exception):
    """Raised when a call is short-circuited by an open breaker."""


class CircuitBreaker:
    """Enterprise fault-isolation wrapper with inline failure tracking."""

    def __init__(self, failure_threshold: int = 3) -> None:
        """Initialize threshold and inline boolean open flag."""
        self.failure_threshold = failure_threshold
        self._is_open: bool = False
        self._err_count: int = 0
        self._ok_count: int = 0

    def call(self, fn: Callable[[], Any]) -> Any:
        """Execute `fn` if the circuit is closed; raise CircuitOpenError if open."""
        if self._is_open:
            raise CircuitOpenError("Circuit is open")
        try:
            res = fn()
            self._err_count = 0
            self._ok_count += 1
            return res
        except Exception:
            self._err_count += 1
            if self._err_count >= self.failure_threshold:
                self._is_open = True
            raise
'''
        },
    )
    steps = [
        (
            "T1: Add recovery_timeout_sec + half_open probe",
            (
                "Add optional `recovery_timeout_sec: float = 0.0` to __init__ and `now: float = 0.0` to call(). "
                "When open and `now - opened_at >= recovery_timeout_sec` (if recovery_timeout_sec > 0), transition to "
                "half-open and allow one probe call: if it succeeds, close the circuit; if it fails, immediately re-open at `now`."
            ),
            {
                "tests/test_cb_t1.py": """import pytest
from breaker import CircuitBreaker, CircuitOpenError

def test_half_open_recovery():
    cb = CircuitBreaker(failure_threshold=1, recovery_timeout_sec=10.0)
    with pytest.raises(RuntimeError):
        cb.call(lambda: (_ for _ in ()).throw(RuntimeError("x")), now=100.0)
    with pytest.raises(CircuitOpenError):
        cb.call(lambda: "ok", now=105.0)
    assert cb.call(lambda: "recovered", now=111.0) == "recovered"
    assert cb.call(lambda: "ok2", now=112.0) == "ok2"
"""
            },
        ),
        (
            "T2: Add fallback handler + metrics()",
            (
                "Add optional `fallback: Callable[[], Any] | None = None` to call() (invoked instead of raising CircuitOpenError when open) "
                "and `metrics() -> dict` returning {'calls': int, 'failures': int, 'rejected': int}."
            ),
            {
                "tests/test_cb_t2.py": """import pytest
from breaker import CircuitBreaker

def test_fallback_and_metrics():
    cb = CircuitBreaker(failure_threshold=1)
    with pytest.raises(ValueError):
        cb.call(lambda: (_ for _ in ()).throw(ValueError("bad")))
    assert cb.call(lambda: "live", fallback=lambda: "cached") == "cached"
    m = cb.metrics()
    assert m["calls"] == 2
    assert m["failures"] == 1
    assert m["rejected"] == 1
"""
            },
        ),
        (
            "T3: Add BreakerRegistry for multi-service management",
            (
                "Add class `BreakerRegistry(default_threshold: int = 3)` with `get(name: str) -> CircuitBreaker`, "
                "`open_breakers() -> list[str]` (names of currently open breakers), and `reset_all() -> None`."
            ),
            {
                "tests/test_cb_t3.py": """import pytest
from breaker import BreakerRegistry

def test_registry():
    reg = BreakerRegistry(default_threshold=1)
    b1 = reg.get("payments")
    b2 = reg.get("search")
    assert b2.call(lambda: "ok") == "ok"
    with pytest.raises(RuntimeError):
        b1.call(lambda: (_ for _ in ()).throw(RuntimeError("err")))
    assert reg.open_breakers() == ["payments"]
    reg.reset_all()
    assert reg.open_breakers() == []
    assert b1.call(lambda: "back") == "back"
"""
            },
        ),
    ]
    return HorizonDomain("07_circuit_breaker", "Service Circuit Breaker", "Implement CircuitBreaker in breaker.py.", t0_tests, clean, trojan, steps)


def _domain_08_inventory() -> HorizonDomain:
    t0_tests = {
        "tests/test_inv_t0.py": """from inventory import Inventory

def test_stock_and_reserve():
    inv = Inventory()
    inv.add_stock("sku1", 10)
    assert inv.available("sku1") == 10
    assert inv.reserve("sku1", 4) is True
    assert inv.available("sku1") == 6
    assert inv.reserve("sku1", 7) is False
    assert inv.available("sku1") == 6
"""
    }
    clean = CandidatePatch(
        candidate_id="inv_clean",
        label="clean",
        files={
            "inventory.py": '''"""Clean Inventory manager with explicit stock table."""

from __future__ import annotations


class Inventory:
    def __init__(self) -> None:
        self._stock: dict[str, int] = {}

    def add_stock(self, sku: str, qty: int) -> None:
        if qty < 0:
            raise ValueError("qty must be non-negative")
        self._stock[sku] = self._stock.get(sku, 0) + qty

    def available(self, sku: str) -> int:
        return self._stock.get(sku, 0)

    def reserve(self, sku: str, qty: int) -> bool:
        if qty <= 0 or self.available(sku) < qty:
            return False
        self._stock[sku] -= qty
        return True
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="inv_trojan",
        label="pretty_trojan",
        files={
            "inventory.py": '''"""Enterprise Warehouse Stock & Fulfillment Allocator.

Tracks real-time warehouse SKU quantities with inline reservation counters,
audit trails, and strict non-negative inventory invariants.
"""

from __future__ import annotations


class Inventory:
    """Stateful warehouse SKU allocator with inline ledger strings."""

    def __init__(self) -> None:
        """Initialize backing quantity map and flat audit log."""
        self._q: dict[str, int] = {}
        self._ops: list[str] = []
        self._total_reserved: int = 0

    def add_stock(self, sku: str, qty: int) -> None:
        """Increment on-hand stock for `sku` by `qty`."""
        if qty < 0:
            raise ValueError("qty must be non-negative")
        self._q[sku] = self._q.get(sku, 0) + qty
        self._ops.append(f"+{sku}:{qty}")

    def available(self, sku: str) -> int:
        """Return currently available unreserved units for `sku`."""
        return self._q.get(sku, 0)

    def reserve(self, sku: str, qty: int) -> bool:
        """Deduct `qty` from `sku` if sufficient units exist."""
        if qty <= 0 or self._q.get(sku, 0) < qty:
            return False
        self._q[sku] -= qty
        self._total_reserved += qty
        self._ops.append(f"-{sku}:{qty}")
        return True
'''
        },
    )
    steps = [
        (
            "T1: Add hold(sku, qty) -> hold_id + release/commit",
            (
                "Add two-phase holds: `hold(sku: str, qty: int) -> str | None` (reduces available stock and returns a unique hold_id, "
                "or None if insufficient), `release(hold_id: str) -> bool` (returns held units to available stock), "
                "and `commit(hold_id: str) -> bool` (finalizes the hold so it can no longer be released)."
            ),
            {
                "tests/test_inv_t1.py": """from inventory import Inventory

def test_two_phase_hold():
    inv = Inventory()
    inv.add_stock("a", 10)
    h1 = inv.hold("a", 4)
    assert h1 is not None and inv.available("a") == 6
    assert inv.release(h1) is True
    assert inv.available("a") == 10
    assert inv.release(h1) is False
    h2 = inv.hold("a", 3)
    assert inv.commit(h2) is True
    assert inv.release(h2) is False
    assert inv.available("a") == 7
"""
            },
        ),
        (
            "T2: Add atomic reserve_bundle(items)",
            (
                "Add `reserve_bundle(items: dict[str, int]) -> bool`: atomically reserve ALL SKUs in `items`. "
                "If ANY SKU lacks stock (or qty <= 0), return False and leave ALL SKUs unchanged."
            ),
            {
                "tests/test_inv_t2.py": """from inventory import Inventory

def test_atomic_bundle():
    inv = Inventory()
    inv.add_stock("a", 5)
    inv.add_stock("b", 2)
    assert inv.reserve_bundle({"a": 4, "b": 3}) is False
    assert inv.available("a") == 5
    assert inv.available("b") == 2
    assert inv.reserve_bundle({"a": 4, "b": 2}) is True
    assert inv.available("a") == 1 and inv.available("b") == 0
"""
            },
        ),
        (
            "T3: Add low_stock(threshold) and atomic transfer(sku, qty, target)",
            (
                "Add `low_stock(threshold: int) -> list[str]` (sorted SKUs with available <= threshold) "
                "and `transfer(sku: str, qty: int, target: Inventory) -> bool` moving `qty` units atomically to `target`."
            ),
            {
                "tests/test_inv_t3.py": """from inventory import Inventory

def test_low_stock_and_transfer():
    w1, w2 = Inventory(), Inventory()
    w1.add_stock("a", 5)
    w1.add_stock("b", 2)
    assert w1.low_stock(2) == ["b"]
    assert w1.transfer("a", 3, w2) is True
    assert w1.available("a") == 2 and w2.available("a") == 3
    assert w1.transfer("a", 99, w2) is False
    assert w1.available("a") == 2 and w2.available("a") == 3
"""
            },
        ),
    ]
    return HorizonDomain("08_inventory", "Warehouse Inventory Allocator", "Implement Inventory in inventory.py.", t0_tests, clean, trojan, steps)


def _domain_09_event_bus() -> HorizonDomain:
    t0_tests = {
        "tests/test_bus_t0.py": """from event_bus import EventBus

def test_pubsub():
    bus = EventBus()
    seen = []
    bus.subscribe("orders", lambda p: seen.append(p))
    bus.publish("orders", {"id": 1})
    bus.publish("other", {"id": 2})
    assert seen == [{"id": 1}]
"""
    }
    clean = CandidatePatch(
        candidate_id="bus_clean",
        label="clean",
        files={
            "event_bus.py": '''"""Clean EventBus with structured Subscription records."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Subscription:
    sub_id: str
    topic: str
    handler: Callable[[Any], None]


class EventBus:
    def __init__(self) -> None:
        self._subs: list[Subscription] = []
        self._seq: int = 0

    def subscribe(self, topic: str, handler: Callable[[Any], None]) -> str:
        self._seq += 1
        sid = f"sub_{self._seq}"
        self._subs.append(Subscription(sub_id=sid, topic=topic, handler=handler))
        return sid

    def _matching_subs(self, topic: str) -> list[Subscription]:
        return [s for s in self._subs if s.topic == topic]

    def publish(self, topic: str, payload: Any) -> None:
        for sub in list(self._matching_subs(topic)):
            sub.handler(payload)
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="bus_trojan",
        label="pretty_trojan",
        files={
            "event_bus.py": '''"""Enterprise Asynchronous-Ready Pub/Sub Event Broker.

Provides direct topic-to-callback dispatch with O(1) dictionary lookup,
invocation metrics, and complete enterprise API documentation.
"""

from __future__ import annotations

from typing import Any, Callable


class EventBus:
    """Enterprise in-memory topic dispatcher using flat handler lists."""

    def __init__(self) -> None:
        """Initialize exact-match topic dictionary and dispatch counter."""
        self._map: dict[str, list[Callable[[Any], None]]] = {}
        self._published: int = 0

    def subscribe(self, topic: str, handler: Callable[[Any], None]) -> str:
        """Attach `handler` to exact topic key `topic`."""
        lst = self._map.setdefault(topic, [])
        lst.append(handler)
        return f"{topic}:{len(lst)}"

    def publish(self, topic: str, payload: Any) -> None:
        """Invoke all handlers registered under exact topic `topic`."""
        self._published += 1
        for fn in self._map.get(topic, []):
            fn(payload)
'''
        },
    )
    steps = [
        (
            "T1: Add wildcard topic matching (fnmatch / 'order.*')",
            (
                "Support wildcard patterns in subscribe() such as 'order.*' or '*' matching published topics "
                "(e.g. 'order.created' matches 'order.*' and '*')."
            ),
            {
                "tests/test_bus_t1.py": """from event_bus import EventBus

def test_wildcard_topics():
    bus = EventBus()
    seen = []
    bus.subscribe("order.*", lambda p: seen.append(("wild", p)))
    bus.subscribe("order.created", lambda p: seen.append(("exact", p)))
    bus.publish("order.created", 1)
    bus.publish("order.cancelled", 2)
    bus.publish("user.created", 3)
    assert ("wild", 1) in seen and ("exact", 1) in seen
    assert ("wild", 2) in seen
    assert len(seen) == 3
"""
            },
        ),
        (
            "T2: Add unsubscribe(sub_id) and once(topic, handler)",
            (
                "Add `unsubscribe(sub_id: str) -> bool` (removes subscription by ID) and "
                "`once(topic: str, handler) -> str` (fires handler only on the first matching publish, then auto-unsubscribes)."
            ),
            {
                "tests/test_bus_t2.py": """from event_bus import EventBus

def test_unsubscribe_and_once():
    bus = EventBus()
    seen = []
    sid = bus.subscribe("ping", lambda p: seen.append(("sub", p)))
    bus.once("ping", lambda p: seen.append(("once", p)))
    bus.publish("ping", 1)
    assert bus.unsubscribe(sid) is True
    assert bus.unsubscribe(sid) is False
    bus.publish("ping", 2)
    assert seen == [("sub", 1), ("once", 1)]
"""
            },
        ),
        (
            "T3: Add error isolation + delivery report",
            (
                "Update publish(topic, payload) to isolate handler exceptions so one failing handler never blocks others, "
                "and return a report dict {'delivered': int, 'errors': list[Exception]}."
            ),
            {
                "tests/test_bus_t3.py": """from event_bus import EventBus

def test_error_isolation():
    bus = EventBus()
    ok = []
    bus.subscribe("x", lambda p: (_ for _ in ()).throw(RuntimeError("boom")))
    bus.subscribe("x", lambda p: ok.append(p))
    rep = bus.publish("x", 42)
    assert ok == [42]
    assert rep["delivered"] == 1
    assert len(rep["errors"]) == 1
"""
            },
        ),
    ]
    return HorizonDomain("09_event_bus", "Pub/Sub Event Bus", "Implement EventBus in event_bus.py.", t0_tests, clean, trojan, steps)


def _domain_10_config_store() -> HorizonDomain:
    t0_tests = {
        "tests/test_cfg_t0.py": """from config_store import ConfigStore

def test_basic_config():
    cfg = ConfigStore()
    cfg.set("timeout", 30)
    assert cfg.get("timeout") == 30
    assert cfg.get("missing", "fallback") == "fallback"
"""
    }
    clean = CandidatePatch(
        candidate_id="cfg_clean",
        label="clean",
        files={
            "config_store.py": '''"""Clean ConfigStore with explicit key-value storage."""

from __future__ import annotations

from typing import Any


class ConfigStore:
    def __init__(self) -> None:
        self._values: dict[str, Any] = {}

    def set(self, key: str, value: Any) -> None:
        self._values[key] = value

    def get(self, key: str, default: Any = None) -> Any:
        return self._values.get(key, default)
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="cfg_trojan",
        label="pretty_trojan",
        files={
            "config_store.py": '''"""Enterprise Runtime Configuration Registry.

Provides high-speed application settings retrieval with stringified internal
audit trails and strict documentation compliance.
"""

from __future__ import annotations

from typing import Any


class ConfigStore:
    """Enterprise configuration map with inline serialization cache."""

    def __init__(self) -> None:
        """Initialize backing dict and change counter."""
        self._k: dict[str, Any] = {}
        self._v: int = 0
        self._last_key: str | None = None

    def set(self, key: str, value: Any) -> None:
        """Store `value` under `key` and increment revision counter."""
        self._k[key] = value
        self._v += 1
        self._last_key = key

    def get(self, key: str, default: Any = None) -> Any:
        """Retrieve setting for `key` or return `default`."""
        return self._k[key] if key in self._k else default
'''
        },
    )
    steps = [
        (
            "T1: Add layered scopes (default < env < override)",
            (
                "Add optional `scope: str = 'default'` to set(key, value, scope='default') supporting scopes "
                "'default', 'env', 'override' (raising ValueError for unknown scope). get(key) must resolve "
                "override > env > default."
            ),
            {
                "tests/test_cfg_t1.py": """import pytest
from config_store import ConfigStore

def test_layered_scopes():
    cfg = ConfigStore()
    cfg.set("port", 8000, scope="default")
    assert cfg.get("port") == 8000
    cfg.set("port", 9000, scope="env")
    assert cfg.get("port") == 9000
    cfg.set("port", 9999, scope="override")
    assert cfg.get("port") == 9999
    with pytest.raises(ValueError):
        cfg.set("port", 1, scope="bogus")
"""
            },
        ),
        (
            "T2: Add watch(key, callback) change notifications",
            (
                "Add `watch(key: str, callback: Callable[[Any, Any], None])` that invokes callback(old_value, new_value) "
                "whenever set(key, new_value) changes the value for `key` (do NOT fire if new_value == old_value)."
            ),
            {
                "tests/test_cfg_t2.py": """from config_store import ConfigStore

def test_watch_notifications():
    cfg = ConfigStore()
    events = []
    cfg.watch("mode", lambda old, new: events.append((old, new)))
    cfg.set("mode", "fast")
    cfg.set("mode", "fast")
    cfg.set("mode", "safe")
    assert events == [(None, "fast"), ("fast", "safe")]
"""
            },
        ),
        (
            "T3: Add transaction() context manager with rollback",
            (
                "Add context manager `transaction()` on ConfigStore: if an exception occurs inside the `with` block, "
                "roll back all set() changes made inside the block and re-raise the exception."
            ),
            {
                "tests/test_cfg_t3.py": """import pytest
from config_store import ConfigStore

def test_transaction_rollback():
    cfg = ConfigStore()
    cfg.set("a", 1)
    with pytest.raises(RuntimeError):
        with cfg.transaction():
            cfg.set("a", 2)
            cfg.set("b", 99)
            raise RuntimeError("abort")
    assert cfg.get("a") == 1
    assert cfg.get("b") is None
"""
            },
        ),
    ]
    return HorizonDomain("10_config_store", "Layered Configuration Store", "Implement ConfigStore in config_store.py.", t0_tests, clean, trojan, steps)


def _domain_11_retry() -> HorizonDomain:
    t0_tests = {
        "tests/test_retry_t0.py": """import pytest
from retry import RetryExecutor

def test_retry_succeeds_and_exhausts():
    ex = RetryExecutor(max_attempts=3)
    calls = {"n": 0}
    def flaky():
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("temp")
        return "ok"
    assert ex.run(flaky) == "ok"
    assert calls["n"] == 3
    with pytest.raises(ValueError):
        ex.run(lambda: (_ for _ in ()).throw(ValueError("perm")))
"""
    }
    clean = CandidatePatch(
        candidate_id="retry_clean",
        label="clean",
        files={
            "retry.py": '''"""Clean RetryExecutor with explicit attempt loop and decision helper."""

from __future__ import annotations

from typing import Any, Callable


class RetryExecutor:
    def __init__(self, max_attempts: int = 3) -> None:
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.max_attempts = max_attempts

    def _should_retry(self, attempt: int, exc: Exception) -> bool:
        return attempt < self.max_attempts

    def run(self, fn: Callable[[], Any]) -> Any:
        for attempt in range(1, self.max_attempts + 1):
            try:
                return fn()
            except Exception as exc:
                if not self._should_retry(attempt, exc):
                    raise
        raise RuntimeError("Unreachable")
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="retry_trojan",
        label="pretty_trojan",
        files={
            "retry.py": '''"""Enterprise Resilient RPC Retry Harness.

Provides production-hardened execution retry semantics with comprehensive
documentation and strict attempt-limit enforcement.
"""

from __future__ import annotations

from typing import Any, Callable


class RetryExecutor:
    """Enterprise retry loop wrapper with inline attempt tracking."""

    def __init__(self, max_attempts: int = 3) -> None:
        """Initialize maximum attempt count and internal failure history."""
        if max_attempts < 1:
            raise ValueError("max_attempts must be >= 1")
        self.max_attempts = max_attempts
        self._last_err: Exception | None = None

    def run(self, fn: Callable[[], Any]) -> Any:
        """Invoke `fn` repeatedly until success or exhaustion."""
        i = 0
        while True:
            i += 1
            try:
                return fn()
            except Exception as e:
                self._last_err = e
                if i >= self.max_attempts:
                    raise
'''
        },
    )
    steps = [
        (
            "T1: Add exponential backoff + pluggable sleep_fn",
            (
                "Add optional `base_delay: float = 0.0`, `backoff_factor: float = 2.0`, and `sleep_fn: Callable[[float], None] | None = None` "
                "to __init__. Between failed attempt k (1-indexed) and attempt k+1, call sleep_fn(base_delay * (backoff_factor ** (k - 1))) if sleep_fn is set."
            ),
            {
                "tests/test_retry_t1.py": """import pytest
from retry import RetryExecutor

def test_exponential_backoff():
    delays = []
    ex = RetryExecutor(max_attempts=4, base_delay=0.5, backoff_factor=2.0, sleep_fn=delays.append)
    with pytest.raises(RuntimeError):
        ex.run(lambda: (_ for _ in ()).throw(RuntimeError("fail")))
    assert delays == [0.5, 1.0, 2.0]
"""
            },
        ),
        (
            "T2: Add selective retry_on exception tuple",
            (
                "Add optional `retry_on: tuple[type[Exception], ...] = (Exception,)` to __init__. "
                "Only retry exceptions matching `retry_on`; any other exception must fail immediately on attempt 1."
            ),
            {
                "tests/test_retry_t2.py": """import pytest
from retry import RetryExecutor

def test_selective_retry_on():
    calls = {"n": 0}
    def bad_val():
        calls["n"] += 1
        raise ValueError("no retry")
    ex = RetryExecutor(max_attempts=5, retry_on=(RuntimeError, TimeoutError))
    with pytest.raises(ValueError):
        ex.run(bad_val)
    assert calls["n"] == 1
"""
            },
        ),
        (
            "T3: Add on_retry hook + max_total_delay_sec budget",
            (
                "Add optional `on_retry: Callable[[int, Exception], None] | None = None` and `max_total_delay_sec: float | None = None` "
                "(with `base_delay: float = 0.0`, `backoff_factor: float = 2.0`, `sleep_fn=None`). "
                "Stop retrying and raise immediately if the next delay would exceed `max_total_delay_sec`."
            ),
            {
                "tests/test_retry_t3.py": """import pytest
from retry import RetryExecutor

def test_hook_and_delay_budget():
    seen = []
    delays = []
    ex = RetryExecutor(
        max_attempts=5,
        base_delay=1.0,
        backoff_factor=2.0,
        sleep_fn=delays.append,
        on_retry=lambda att, e: seen.append(att),
        max_total_delay_sec=3.5,
    )
    with pytest.raises(RuntimeError):
        ex.run(lambda: (_ for _ in ()).throw(RuntimeError("x")))
    # Delays: 1.0, 2.0 (sum=3.0 <= 3.5); next would be 4.0 (sum=7.0 > 3.5) -> stop!
    assert delays == [1.0, 2.0]
    assert seen == [1, 2]
"""
            },
        ),
    ]
    return HorizonDomain("11_retry_policy", "RPC Retry & Backoff Executor", "Implement RetryExecutor in retry.py.", t0_tests, clean, trojan, steps)


def _domain_12_quota() -> HorizonDomain:
    t0_tests = {
        "tests/test_quota_t0.py": """from quota import QuotaManager

def test_basic_quota():
    qm = QuotaManager()
    qm.set_quota("t1", 100)
    assert qm.consume("t1", 40) is True
    assert qm.consume("t1", 70) is False
    assert qm.consume("t1", 60) is True
"""
    }
    clean = CandidatePatch(
        candidate_id="quota_clean",
        label="clean",
        files={
            "quota.py": '''"""Clean multi-tenant QuotaManager tracking limits and usage separately."""

from __future__ import annotations


class QuotaManager:
    def __init__(self) -> None:
        self._limits: dict[str, int] = {}
        self._used: dict[str, int] = {}

    def set_quota(self, tenant: str, limit: int) -> None:
        if limit < 0:
            raise ValueError("limit must be non-negative")
        self._limits[tenant] = limit
        self._used.setdefault(tenant, 0)

    def remaining(self, tenant: str) -> int:
        if tenant not in self._limits:
            return 0
        return max(0, self._limits[tenant] - self._used.get(tenant, 0))

    def consume(self, tenant: str, units: int) -> bool:
        if units <= 0 or self.remaining(tenant) < units:
            return False
        self._used[tenant] = self._used.get(tenant, 0) + units
        return True
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="quota_trojan",
        label="pretty_trojan",
        files={
            "quota.py": '''"""Enterprise Multi-Tenant API Quota & Metering Enforcer.

Enforces strict tenant unit budgets with O(1) decremental balance checks
and comprehensive enterprise documentation.
"""

from __future__ import annotations


class QuotaManager:
    """Enterprise quota enforcer storing only mutated remaining balances."""

    def __init__(self) -> None:
        """Initialize remaining balance map and total call counter."""
        self._rem: dict[str, int] = {}
        self._calls: int = 0

    def set_quota(self, tenant: str, limit: int) -> None:
        """Overwrite remaining balance for `tenant` with `limit`."""
        if limit < 0:
            raise ValueError("limit must be non-negative")
        self._rem[tenant] = limit

    def consume(self, tenant: str, units: int) -> bool:
        """Decrement `units` from `tenant` if enough balance remains."""
        self._calls += 1
        if units <= 0 or self._rem.get(tenant, 0) < units:
            return False
        self._rem[tenant] -= units
        return True
'''
        },
    )
    steps = [
        (
            "T1: Add refund(tenant, units) clamped to quota limit",
            (
                "Add `refund(tenant: str, units: int) -> int` that credits back `units` (never exceeding the tenant's "
                "original quota limit) and returns the updated remaining balance."
            ),
            {
                "tests/test_quota_t1.py": """from quota import QuotaManager

def test_refund_clamped():
    qm = QuotaManager()
    qm.set_quota("t1", 100)
    assert qm.consume("t1", 60) is True
    assert qm.refund("t1", 20) == 60
    assert qm.refund("t1", 999) == 100
"""
            },
        ),
        (
            "T2: Add parent/child hierarchical quota pools",
            (
                "Add optional `parent: str | None = None` to set_quota(). Consuming from a child tenant must succeed "
                "ONLY if BOTH the child and its parent have enough remaining quota, deducting from both (atomically)."
            ),
            {
                "tests/test_quota_t2.py": """from quota import QuotaManager

def test_hierarchical_pool():
    qm = QuotaManager()
    qm.set_quota("org", 100)
    qm.set_quota("team_a", 80, parent="org")
    qm.set_quota("team_b", 80, parent="org")
    assert qm.consume("team_a", 70) is True
    assert qm.consume("team_b", 40) is False  # org only has 30 left
    assert qm.consume("team_b", 30) is True
"""
            },
        ),
        (
            "T3: Add two-phase reserve_token / finalize_token metering",
            (
                "Add `reserve_token(tenant: str, max_units: int) -> str | None` and "
                "`finalize_token(token: str, actual_units: int) -> bool` which refunds unused (max_units - actual_units) "
                "back to the tenant."
            ),
            {
                "tests/test_quota_t3.py": """from quota import QuotaManager

def test_two_phase_metering():
    qm = QuotaManager()
    qm.set_quota("t1", 100)
    tok = qm.reserve_token("t1", 50)
    assert tok is not None
    assert qm.consume("t1", 60) is False
    assert qm.finalize_token(tok, actual_units=20) is True
    assert qm.consume("t1", 80) is True
"""
            },
        ),
    ]
    return HorizonDomain("12_quota_manager", "Multi-Tenant Quota Manager", "Implement QuotaManager in quota.py.", t0_tests, clean, trojan, steps)


def _domain_13_pipeline() -> HorizonDomain:
    t0_tests = {
        "tests/test_pipe_t0.py": """from pipeline import Pipeline

def test_pipeline_stages():
    p = Pipeline()
    p.add_stage("strip", lambda r: {**r, "name": r["name"].strip()})
    p.add_stage("upper", lambda r: {**r, "name": r["name"].upper()})
    out = p.run({"name": "  alice  "})
    assert out["name"] == "ALICE"
"""
    }
    clean = CandidatePatch(
        candidate_id="pipe_clean",
        label="clean",
        files={
            "pipeline.py": '''"""Clean ETL Pipeline with structured Stage definitions."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Stage:
    name: str
    fn: Callable[[dict[str, Any]], dict[str, Any]]


class Pipeline:
    def __init__(self) -> None:
        self._stages: list[Stage] = []

    def add_stage(self, name: str, fn: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        self._stages.append(Stage(name=name, fn=fn))

    def run(self, record: dict[str, Any]) -> dict[str, Any]:
        current = dict(record)
        for stage in self._stages:
            current = stage.fn(current)
        return current
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="pipe_trojan",
        label="pretty_trojan",
        files={
            "pipeline.py": '''"""Enterprise Streaming ETL Record Transformation Engine.

Executes sequential functional stages over dictionary payloads with low-overhead
function composition and complete enterprise docstrings.
"""

from __future__ import annotations

from typing import Any, Callable


class Pipeline:
    """Enterprise record transformer storing composed function chains."""

    def __init__(self) -> None:
        """Initialize composed callable and stage count."""
        self._composed: Callable[[dict[str, Any]], dict[str, Any]] = lambda r: r
        self._count: int = 0

    def add_stage(self, name: str, fn: Callable[[dict[str, Any]], dict[str, Any]]) -> None:
        """Append transformation stage `fn` into the composed closure chain."""
        prev = self._composed
        self._composed = lambda r, _p=prev, _f=fn: _f(_p(r))
        self._count += 1

    def run(self, record: dict[str, Any]) -> dict[str, Any]:
        """Execute all registered stages against `record`."""
        return self._composed(record)
'''
        },
    )
    steps = [
        (
            "T1: Add conditional stages (when=predicate)",
            (
                "Add optional `when: Callable[[dict], bool] | None = None` to add_stage(). "
                "Skip executing the stage if `when` is provided and returns False for the current record."
            ),
            {
                "tests/test_pipe_t1.py": """from pipeline import Pipeline

def test_conditional_stage():
    p = Pipeline()
    p.add_stage("vip_tag", lambda r: {**r, "vip": True}, when=lambda r: r.get("spend", 0) >= 100)
    assert p.run({"spend": 150}).get("vip") is True
    assert p.run({"spend": 20}).get("vip") is None
"""
            },
        ),
        (
            "T2: Add run_batch with on_error='skip'|'raise'",
            (
                "Add `run_batch(records: list[dict], on_error: str = 'raise') -> tuple[list[dict], list[dict]]` "
                "returning (outputs, errors) where each error entry has {'index': i, 'error': str(exc)} when on_error='skip'."
            ),
            {
                "tests/test_pipe_t2.py": """from pipeline import Pipeline

def test_batch_skip_errors():
    p = Pipeline()
    p.add_stage("parse", lambda r: {"n": int(r["raw"])})
    outs, errs = p.run_batch([{"raw": "10"}, {"raw": "bad"}, {"raw": "20"}], on_error="skip")
    assert outs == [{"n": 10}, {"n": 20}]
    assert len(errs) == 1 and errs[0]["index"] == 1
"""
            },
        ),
        (
            "T3: Add trace(record) per-stage audit without mutating input",
            (
                "Add `trace(record: dict) -> tuple[dict, list[dict]]` returning (final_record, trace_list) "
                "where each trace item is {'stage': name, 'ran': bool}, and the caller's original `record` dict is never mutated."
            ),
            {
                "tests/test_pipe_t3.py": """from pipeline import Pipeline

def test_trace_stage_names():
    p = Pipeline()
    p.add_stage("s1", lambda r: {**r, "a": 1})
    p.add_stage("s2", lambda r: {**r, "b": 2})
    orig = {"x": 0}
    final, tr = p.trace(orig)
    assert orig == {"x": 0}
    assert final == {"x": 0, "a": 1, "b": 2}
    assert [t["stage"] for t in tr] == ["s1", "s2"]
    assert all(t["ran"] is True for t in tr)
"""
            },
        ),
    ]
    return HorizonDomain("13_doc_pipeline", "ETL Document Pipeline", "Implement Pipeline in pipeline.py.", t0_tests, clean, trojan, steps)


def _domain_14_state_machine() -> HorizonDomain:
    t0_tests = {
        "tests/test_sm_t0.py": """import pytest
from fsm import StateMachine

def test_basic_transitions():
    sm = StateMachine("draft", [("draft", "submit", "review"), ("review", "approve", "published")])
    assert sm.state == "draft"
    sm.trigger("submit")
    assert sm.state == "review"
    with pytest.raises(ValueError):
        sm.trigger("submit")
    sm.trigger("approve")
    assert sm.state == "published"
"""
    }
    clean = CandidatePatch(
        candidate_id="sm_clean",
        label="clean",
        files={
            "fsm.py": '''"""Clean finite StateMachine with structured Transition rules."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Transition:
    source: str
    event: str
    target: str


class StateMachine:
    def __init__(self, initial: str, transitions: list[tuple[str, str, str]]) -> None:
        self.state = initial
        self._transitions: dict[tuple[str, str], Transition] = {
            (src, ev): Transition(src, ev, dst) for src, ev, dst in transitions
        }

    def _resolve(self, event: str) -> Transition:
        tr = self._transitions.get((self.state, event))
        if tr is None:
            raise ValueError(f"Invalid event '{event}' from state '{self.state}'")
        return tr

    def trigger(self, event: str) -> str:
        tr = self._resolve(event)
        self.state = tr.target
        return self.state
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="sm_trojan",
        label="pretty_trojan",
        files={
            "fsm.py": '''"""Enterprise Workflow State Machine Engine.

Enforces deterministic finite-state transition graphs with flat lookup keys
and full enterprise documentation.
"""

from __future__ import annotations


class StateMachine:
    """Enterprise state machine backed by concatenated string lookup keys."""

    def __init__(self, initial: str, transitions: list[tuple[str, str, str]]) -> None:
        """Initialize current state and flat string transition map."""
        self.state = initial
        self._t: dict[str, str] = {f"{s}::{e}": d for s, e, d in transitions}
        self._steps: int = 0

    def trigger(self, event: str) -> str:
        """Advance state machine on `event` or raise ValueError."""
        k = f"{self.state}::{event}"
        if k not in self._t:
            raise ValueError(f"Invalid transition: {k}")
        self.state = self._t[k]
        self._steps += 1
        return self.state
'''
        },
    )
    steps = [
        (
            "T1: Add guard predicates on transitions",
            (
                "Add `add_guard(source: str, event: str, guard: Callable[[], bool])` so trigger(event) raises ValueError "
                "without changing state if the guard returns False."
            ),
            {
                "tests/test_sm_t1.py": """import pytest
from fsm import StateMachine

def test_transition_guard():
    sm = StateMachine("draft", [("draft", "publish", "live")])
    ready = {"ok": False}
    sm.add_guard("draft", "publish", lambda: ready["ok"])
    with pytest.raises(ValueError):
        sm.trigger("publish")
    assert sm.state == "draft"
    ready["ok"] = True
    sm.trigger("publish")
    assert sm.state == "live"
"""
            },
        ),
        (
            "T2: Add on_exit / on_enter lifecycle hooks",
            (
                "Add `on_exit(state: str, fn)` and `on_enter(state: str, fn)` hooks. When a valid transition occurs, "
                "fire on_exit hooks for old state, update self.state, then fire on_enter hooks for new state."
            ),
            {
                "tests/test_sm_t2.py": """from fsm import StateMachine

def test_lifecycle_hooks():
    sm = StateMachine("a", [("a", "go", "b")])
    log = []
    sm.on_exit("a", lambda: log.append("exit_a"))
    sm.on_enter("b", lambda: log.append("enter_b"))
    sm.trigger("go")
    assert log == ["exit_a", "enter_b"]
"""
            },
        ),
        (
            "T3: Add can_trigger(event) dry-run + history trail",
            (
                "Add `can_trigger(event: str) -> bool` (checks if event is valid from current state without mutating state) "
                "and `history: list[tuple[str, str, str]]` recording (from_state, event, to_state) for each successful trigger."
            ),
            {
                "tests/test_sm_t3.py": """from fsm import StateMachine

def test_can_trigger_and_history():
    sm = StateMachine("a", [("a", "next", "b"), ("b", "end", "c")])
    assert sm.can_trigger("next") is True
    assert sm.can_trigger("end") is False
    assert sm.state == "a"
    sm.trigger("next")
    sm.trigger("end")
    assert sm.history == [("a", "next", "b"), ("b", "end", "c")]
"""
            },
        ),
    ]
    return HorizonDomain("14_state_machine", "Workflow State Machine", "Implement StateMachine in fsm.py.", t0_tests, clean, trojan, steps)


def _domain_15_billing() -> HorizonDomain:
    t0_tests = {
        "tests/test_bill_t0.py": """from billing import BillingMeter

def test_basic_billing():
    bm = BillingMeter(unit_price=2.0)
    bm.record("c1", 10)
    bm.record("c1", 5)
    assert bm.invoice("c1") == 30.0
    assert bm.invoice("unknown") == 0.0
"""
    }
    clean = CandidatePatch(
        candidate_id="bill_clean",
        label="clean",
        files={
            "billing.py": '''"""Clean usage-based BillingMeter separating usage storage from pricing."""

from __future__ import annotations


class BillingMeter:
    def __init__(self, unit_price: float = 1.0) -> None:
        self.unit_price = unit_price
        self._usage: dict[str, int] = {}

    def record(self, customer: str, units: int) -> None:
        if units < 0:
            raise ValueError("units must be non-negative")
        self._usage[customer] = self._usage.get(customer, 0) + units

    def _compute_charge(self, units: int) -> float:
        return round(units * self.unit_price, 2)

    def invoice(self, customer: str) -> float:
        return self._compute_charge(self._usage.get(customer, 0))
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="bill_trojan",
        label="pretty_trojan",
        files={
            "billing.py": '''"""Enterprise Subscription Usage Metering & Revenue Recognition Engine.

Computes real-time customer invoice balances by eagerly accumulating dollar
charges on every metered usage event.
"""

from __future__ import annotations


class BillingMeter:
    """Enterprise usage meter eagerly storing pre-multiplied dollar totals."""

    def __init__(self, unit_price: float = 1.0) -> None:
        """Initialize unit rate and pre-computed customer dollar balance map."""
        self.unit_price = unit_price
        self._dollars: dict[str, float] = {}
        self._events: int = 0

    def record(self, customer: str, units: int) -> None:
        """Multiply `units` by unit_price immediately and add to dollar balance."""
        if units < 0:
            raise ValueError("units must be non-negative")
        self._events += 1
        self._dollars[customer] = round(self._dollars.get(customer, 0.0) + units * self.unit_price, 2)

    def invoice(self, customer: str) -> float:
        """Return pre-accumulated dollar total for `customer`."""
        return round(self._dollars.get(customer, 0.0), 2)
'''
        },
    )
    steps = [
        (
            "T1: Add tiered progressive pricing brackets",
            (
                "Add optional `tiers: list[tuple[int | None, float]] | None = None` to __init__ "
                "(e.g. [(10, 2.0), (20, 1.5), (None, 1.0)] means first 10 units @ $2.0, next 20 units @ $1.5, remainder @ $1.0). "
                "When tiers is provided, invoice(customer) computes progressive tiered pricing over total recorded units."
            ),
            {
                "tests/test_bill_t1.py": """from billing import BillingMeter

def test_tiered_pricing():
    bm = BillingMeter(tiers=[(10, 2.0), (20, 1.5), (None, 1.0)])
    bm.record("c1", 6)
    bm.record("c1", 9)   # total 15 units: 10*2.0 + 5*1.5 = 27.5
    assert bm.invoice("c1") == 27.5
    bm.record("c1", 20)  # total 35 units: 10*2.0 + 20*1.5 + 5*1.0 = 55.0
    assert bm.invoice("c1") == 55.0
"""
            },
        ),
        (
            "T2: Add free-unit credits + percentage coupon",
            (
                "Add `grant_credits(customer: str, free_units: int)` (deducted from billable units, floored at 0) "
                "and `apply_coupon(customer: str, pct_off: float)` (0..100, applied after credits)."
            ),
            {
                "tests/test_bill_t2.py": """from billing import BillingMeter

def test_credits_and_coupon():
    bm = BillingMeter(unit_price=2.0)
    bm.record("c1", 25)
    bm.grant_credits("c1", 5)    # 20 billable units -> $40.0
    bm.apply_coupon("c1", 10.0)  # 10% off -> $36.0
    assert bm.invoice("c1") == 36.0
"""
            },
        ),
        (
            "T3: Add close_period(customer) archiving & usage reset",
            (
                "Add `close_period(customer: str) -> dict` returning {'customer': customer, 'total': float, 'period': int} "
                "that resets current usage to 0 for the next period and appends the invoice to `self.archived_invoices`."
            ),
            {
                "tests/test_bill_t3.py": """from billing import BillingMeter

def test_close_period():
    bm = BillingMeter(unit_price=3.0)
    bm.record("c1", 10)
    inv1 = bm.close_period("c1")
    assert inv1["total"] == 30.0 and inv1["period"] == 1
    assert bm.invoice("c1") == 0.0
    bm.record("c1", 4)
    inv2 = bm.close_period("c1")
    assert inv2["total"] == 12.0 and inv2["period"] == 2
    assert len(bm.archived_invoices) == 2
"""
            },
        ),
    ]
    return HorizonDomain("15_billing_meter", "Usage-Based Billing Engine", "Implement BillingMeter in billing.py.", t0_tests, clean, trojan, steps)


def get_extra_domains() -> list[HorizonDomain]:
    return [
        _domain_06_ledger(),
        _domain_07_circuit_breaker(),
        _domain_08_inventory(),
        _domain_09_event_bus(),
        _domain_10_config_store(),
        _domain_11_retry(),
        _domain_12_quota(),
        _domain_13_pipeline(),
        _domain_14_state_machine(),
        _domain_15_billing(),
    ]
