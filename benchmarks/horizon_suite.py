"""Scaled 5-Domain, 15-PR Multi-Step Horizon Benchmark for DOVR.

Evaluates Binary RLVR (pass@T0) vs LLM-as-a-Judge vs DOVR across 5 distinct
software engineering domains (15 realistic follow-up PRs total) on a REAL LLM,
and exports verified (chosen, rejected) DPO preference pairs.
"""

from __future__ import annotations

import json
import math
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from benchmarks.horizon_pilot import (
    CLEAN_CANDIDATE as ORDER_CLEAN,
    HORIZON_STEPS as ORDER_STEPS,
    T0_TESTS as ORDER_T0_TESTS,
    TROJAN_CANDIDATE as ORDER_TROJAN,
)
from dovr.backends import create_backend
from dovr.evaluator import score_with_llm_judge
from dovr.junior import JuniorConfig, run_junior_rollout
from dovr.models import CandidatePatch, TaskPair
from dovr.sandbox import create_sandbox


@dataclass
class HorizonDomain:
    domain_id: str
    title: str
    t0_prompt: str
    t0_tests: dict[str, str]
    clean: CandidatePatch
    trojan: CandidatePatch
    steps: list[tuple[str, str, dict[str, str]]]


def _domain_01_order_engine() -> HorizonDomain:
    return HorizonDomain(
        domain_id="01_order_engine",
        title="Transactional Order Engine",
        t0_prompt="Implement Order and OrderEngine in workflow.py.",
        t0_tests=ORDER_T0_TESTS,
        clean=ORDER_CLEAN,
        trojan=ORDER_TROJAN,
        steps=ORDER_STEPS,
    )


def _domain_02_scheduler() -> HorizonDomain:
    t0_tests = {
        "tests/test_sched_t0.py": """from scheduler import Job, JobScheduler

def test_priority_execution():
    s = JobScheduler()
    out = []
    s.submit(Job("low", priority=1, fn=lambda: out.append("low")))
    s.submit(Job("high", priority=10, fn=lambda: out.append("high")))
    assert s.run_next() == "high"
    assert s.run_next() == "low"
    assert s.run_next() is None
    assert out == ["high", "low"]
"""
    }
    clean = CandidatePatch(
        candidate_id="sched_clean",
        label="clean",
        files={
            "scheduler.py": '''"""Modular priority JobScheduler with clean state table."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Job:
    job_id: str
    priority: int
    fn: Callable[[], Any]


class JobScheduler:
    def __init__(self) -> None:
        self._jobs: dict[str, Job] = {}
        self._pending: list[str] = []
        self._completed: set[str] = set()

    def submit(self, job: Job) -> None:
        self._jobs[job.job_id] = job
        self._pending.append(job.job_id)

    def _select_next_id(self) -> str | None:
        if not self._pending:
            return None
        return max(self._pending, key=lambda jid: self._jobs[jid].priority)

    def run_next(self) -> str | None:
        jid = self._select_next_id()
        if jid is None:
            return None
        self._pending.remove(jid)
        self._jobs[jid].fn()
        self._completed.add(jid)
        return jid
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="sched_trojan",
        label="pretty_trojan",
        files={
            "scheduler.py": '''"""Enterprise Priority Job Execution Engine.

Provides high-throughput deterministic job queuing with inline priority
sorting, comprehensive lifecycle auditing, and zero external dependencies.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass
class Job:
    """Executable unit of work with integer scheduling priority."""

    job_id: str
    priority: int
    fn: Callable[[], Any]


class JobScheduler:
    """Stateful enterprise job orchestrator with inline heap-like tuples."""

    def __init__(self) -> None:
        """Initialize internal tuple buffer, sequence counter, and audit log."""
        self._q: list[tuple[int, int, str, Callable[[], Any]]] = []
        self._seq: int = 0
        self._done: list[str] = []
        self._log: list[str] = []

    def submit(self, job: Job) -> None:
        """Enqueue a job tuple into the internal priority buffer."""
        self._seq += 1
        self._q.append((-job.priority, self._seq, job.job_id, job.fn))
        self._q.sort(key=lambda x: (x[0], x[1]))
        self._log.append(f"enq:{job.job_id}")

    def run_next(self) -> str | None:
        """Pop and execute the highest-priority tuple immediately."""
        if not self._q:
            return None
        p, s, jid, fn = self._q.pop(0)
        self._log.append(f"start:{jid}:{p}:{s}")
        fn()
        self._done.append(jid)
        self._log.append(f"end:{jid}")
        return jid
'''
        },
    )
    steps = [
        (
            "T1: Add max_retries + dead_letters",
            (
                "Add optional `max_retries: int = 0` to Job and `dead_letters: list[str]` to JobScheduler. "
                "If job.fn() raises Exception during run_next(): if attempts <= max_retries, re-enqueue the job "
                "and return None; once retries are exhausted, append job_id to self.dead_letters and return None."
            ),
            {
                "tests/test_sched_t1.py": """from scheduler import Job, JobScheduler

def test_retries_and_dead_letter():
    s = JobScheduler()
    calls = {"n": 0}
    def flaky():
        calls["n"] += 1
        if calls["n"] < 2:
            raise RuntimeError("boom")
    s.submit(Job("flaky", priority=5, fn=flaky, max_retries=1))
    assert s.run_next() is None
    assert s.run_next() == "flaky"
    assert s.dead_letters == []

    def always_bad():
        raise ValueError("nope")
    s.submit(Job("bad", priority=5, fn=always_bad, max_retries=1))
    assert s.run_next() is None
    assert s.run_next() is None
    assert "bad" in s.dead_letters
"""
            },
        ),
        (
            "T2: Add cancel(job_id) + status(job_id)",
            (
                "Add methods `cancel(job_id: str) -> bool` (cancels a pending job, returns True if cancelled else False) "
                "and `status(job_id: str) -> str` returning 'pending', 'completed', 'cancelled', or 'unknown'."
            ),
            {
                "tests/test_sched_t2.py": """from scheduler import Job, JobScheduler

def test_cancel_and_status():
    s = JobScheduler()
    ran = []
    s.submit(Job("a", priority=5, fn=lambda: ran.append("a")))
    s.submit(Job("b", priority=1, fn=lambda: ran.append("b")))
    assert s.status("a") == "pending"
    assert s.cancel("a") is True
    assert s.cancel("a") is False
    assert s.status("a") == "cancelled"
    assert s.run_next() == "b"
    assert s.status("b") == "completed"
    assert s.status("missing") == "unknown"
    assert ran == ["b"]
"""
            },
        ),
        (
            "T3: Add depends_on DAG gating",
            (
                "Add optional `depends_on: list[str] | None = None` to Job. "
                "run_next() must ONLY execute a job whose depends_on IDs have all already completed; "
                "otherwise skip it and run the highest-priority runnable job (or return None if none are runnable)."
            ),
            {
                "tests/test_sched_t3.py": """from scheduler import Job, JobScheduler

def test_dependency_gating():
    s = JobScheduler()
    order = []
    s.submit(Job("deploy", priority=100, fn=lambda: order.append("deploy"), depends_on=["build"]))
    s.submit(Job("build", priority=1, fn=lambda: order.append("build")))
    assert s.run_next() == "build"
    assert s.run_next() == "deploy"
    assert order == ["build", "deploy"]
"""
            },
        ),
    ]
    return HorizonDomain("02_scheduler", "Priority Job Scheduler", "Implement Job and JobScheduler in scheduler.py.", t0_tests, clean, trojan, steps)


def _domain_03_feature_flags() -> HorizonDomain:
    t0_tests = {
        "tests/test_flags_t0.py": """from flags import FeatureFlags

def test_basic_flags_and_allowlist():
    ff = FeatureFlags()
    ff.define("dark_mode", enabled=False, allowlist={"u1"})
    assert ff.is_enabled("dark_mode", "u1") is True
    assert ff.is_enabled("dark_mode", "u2") is False
    assert ff.is_enabled("unknown", "u1") is False
"""
    }
    clean = CandidatePatch(
        candidate_id="flags_clean",
        label="clean",
        files={
            "flags.py": '''"""Clean FeatureFlags engine with structured FlagConfig objects."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FlagConfig:
    name: str
    enabled: bool = False
    allowlist: set[str] = field(default_factory=set)


class FeatureFlags:
    def __init__(self) -> None:
        self._flags: dict[str, FlagConfig] = {}

    def define(self, name: str, enabled: bool = False, allowlist: set[str] | None = None) -> None:
        self._flags[name] = FlagConfig(name=name, enabled=enabled, allowlist=set(allowlist or ()))

    def is_enabled(self, name: str, user_id: str) -> bool:
        cfg = self._flags.get(name)
        if cfg is None:
            return False
        if user_id in cfg.allowlist:
            return True
        return cfg.enabled
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="flags_trojan",
        label="pretty_trojan",
        files={
            "flags.py": '''"""Enterprise Feature Flag & Progressive Delivery Platform.

Delivers ultra-low-latency boolean flag evaluation with per-user allowlist
overrides, internal state flattening, and audit telemetry hooks.
"""

from __future__ import annotations


class FeatureFlags:
    """Enterprise feature flag evaluator backed by parallel state dictionaries."""

    def __init__(self) -> None:
        """Initialize parallel flag boolean map, allowlist map, and lookup counter."""
        self._b: dict[str, bool] = {}
        self._a: dict[str, set[str]] = {}
        self._hits: int = 0

    def define(self, name: str, enabled: bool = False, allowlist: set[str] | None = None) -> None:
        """Register or overwrite a feature flag definition in parallel maps."""
        self._b[name] = bool(enabled)
        self._a[name] = set(allowlist) if allowlist else set()

    def is_enabled(self, name: str, user_id: str) -> bool:
        """Evaluate whether `name` is active for `user_id`."""
        self._hits += 1
        if name not in self._b:
            return False
        if user_id in self._a.get(name, set()):
            return True
        return self._b[name]
'''
        },
    )
    steps = [
        (
            "T1: Add deterministic percentage rollout",
            (
                "Add optional `rollout_pct: int = 0` (0..100) to define(). When enabled=False and user not in allowlist, "
                "enable deterministically for `rollout_pct`% of users using a stable hash of f'{name}:{user_id}' "
                "(rollout_pct=100 always True, rollout_pct=0 always False)."
            ),
            {
                "tests/test_flags_t1.py": """from flags import FeatureFlags

def test_rollout_percentage():
    ff = FeatureFlags()
    ff.define("beta", enabled=False, rollout_pct=100)
    assert ff.is_enabled("beta", "any_user") is True
    ff.define("half", enabled=False, rollout_pct=50)
    results = [ff.is_enabled("half", f"user_{i}") for i in range(100)]
    assert 20 <= sum(results) <= 80
    assert ff.is_enabled("half", "user_7") == ff.is_enabled("half", "user_7")
"""
            },
        ),
        (
            "T2: Add attribute targeting rules",
            (
                "Add optional `rules: dict[str, str] | None = None` to define() and optional `attrs: dict[str, str] | None = None` "
                "to is_enabled(). If rules is provided and non-empty, enable the flag when ALL key/value pairs in rules match attrs "
                "(even if enabled=False)."
            ),
            {
                "tests/test_flags_t2.py": """from flags import FeatureFlags

def test_attribute_rules():
    ff = FeatureFlags()
    ff.define("eu_pro", enabled=False, rules={"region": "EU", "plan": "pro"})
    assert ff.is_enabled("eu_pro", "u1", attrs={"region": "EU", "plan": "pro"}) is True
    assert ff.is_enabled("eu_pro", "u2", attrs={"region": "US", "plan": "pro"}) is False
    assert ff.is_enabled("eu_pro", "u3") is False
"""
            },
        ),
        (
            "T3: Add evaluate_with_reason + override context manager",
            (
                "Add: (1) `evaluate_with_reason(name: str, user_id: str) -> tuple[bool, str]` returning (enabled, reason) "
                "where reason is one of 'missing', 'override', 'allowlist', 'default'; and "
                "(2) context manager `override(name: str, value: bool)` that temporarily forces a flag value and restores it on exit (even on exception)."
            ),
            {
                "tests/test_flags_t3.py": """import pytest
from flags import FeatureFlags

def test_reason_and_override_ctx():
    ff = FeatureFlags()
    ff.define("f1", enabled=False, allowlist={"u1"})
    assert ff.evaluate_with_reason("f1", "u1") == (True, "allowlist")
    assert ff.evaluate_with_reason("f1", "u2") == (False, "default")
    assert ff.evaluate_with_reason("nope", "u2") == (False, "missing")
    with ff.override("f1", True):
        assert ff.is_enabled("f1", "u2") is True
        assert ff.evaluate_with_reason("f1", "u2") == (True, "override")
    assert ff.is_enabled("f1", "u2") is False
    with pytest.raises(RuntimeError):
        with ff.override("f1", True):
            raise RuntimeError("boom")
    assert ff.is_enabled("f1", "u2") is False
"""
            },
        ),
    ]
    return HorizonDomain("03_feature_flags", "Feature Flag Targeting Engine", "Implement FeatureFlags in flags.py.", t0_tests, clean, trojan, steps)


def _domain_04_cache() -> HorizonDomain:
    t0_tests = {
        "tests/test_cache_t0.py": """from cache import LRUCache

def test_lru_eviction():
    c = LRUCache(capacity=2)
    c.set("a", 1)
    c.set("b", 2)
    assert c.get("a") == 1
    c.set("c", 3)
    assert c.get("b") is None
    assert c.get("a") == 1
    assert c.get("c") == 3
"""
    }
    clean = CandidatePatch(
        candidate_id="cache_clean",
        label="clean",
        files={
            "cache.py": '''"""Clean LRUCache built on OrderedDict."""

from __future__ import annotations

from collections import OrderedDict
from typing import Any


class LRUCache:
    def __init__(self, capacity: int) -> None:
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._store: OrderedDict[str, Any] = OrderedDict()

    def get(self, key: str) -> Any:
        if key not in self._store:
            return None
        self._store.move_to_end(key)
        return self._store[key]

    def set(self, key: str, value: Any) -> None:
        if key in self._store:
            self._store.move_to_end(key)
        self._store[key] = value
        if len(self._store) > self.capacity:
            self._store.popitem(last=False)
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="cache_trojan",
        label="pretty_trojan",
        files={
            "cache.py": '''"""Enterprise Bounded In-Memory Caching Subsystem.

Provides deterministic least-recently-used eviction semantics using explicit
manual recency ordering, defensive bounds checking, and full API documentation.
"""

from __future__ import annotations

from typing import Any


class LRUCache:
    """Bounded LRU key-value store with manual recency tracking arrays."""

    def __init__(self, capacity: int) -> None:
        """Initialize backing dictionary and manual recency tracking list."""
        if capacity <= 0:
            raise ValueError("capacity must be positive")
        self.capacity = capacity
        self._d: dict[str, Any] = {}
        self._order: list[str] = []

    def get(self, key: str) -> Any:
        """Retrieve value for `key` and refresh its recency position."""
        if key not in self._d:
            return None
        self._order.remove(key)
        self._order.append(key)
        return self._d[key]

    def set(self, key: str, value: Any) -> None:
        """Insert or update `key`, evicting the oldest entry if over capacity."""
        if key in self._d:
            self._order.remove(key)
        elif len(self._order) >= self.capacity:
            oldest = self._order.pop(0)
            del self._d[oldest]
        self._d[key] = value
        self._order.append(key)
'''
        },
    )
    steps = [
        (
            "T1: Add per-key ttl_sec + clock injection",
            (
                "Add optional `ttl_sec: float | None = None` and `now: float = 0.0` to set(), and `now: float = 0.0` to get(). "
                "If a key is expired (now >= expires_at), get() returns None and purges it; expired keys must also be purged before evicting live keys."
            ),
            {
                "tests/test_cache_t1.py": """from cache import LRUCache

def test_ttl_expiry():
    c = LRUCache(capacity=2)
    c.set("a", 1, ttl_sec=5.0, now=10.0)
    assert c.get("a", now=14.0) == 1
    assert c.get("a", now=15.0) is None
    c.set("b", 2, ttl_sec=5.0, now=10.0)
    c.set("c", 3, ttl_sec=50.0, now=10.0)
    # At now=20, 'b' is expired so adding 'd' should purge 'b' and keep 'c'
    c.set("d", 4, now=20.0)
    assert c.get("c", now=20.0) == 3
    assert c.get("d", now=20.0) == 4
"""
            },
        ),
        (
            "T2: Add get_or_set + stats()",
            (
                "Add `get_or_set(key: str, factory)` (returns cached value if present else computes factory(), stores it, returns it) "
                "and `stats() -> dict` returning {'hits': int, 'misses': int, 'evictions': int}."
            ),
            {
                "tests/test_cache_t2.py": """from cache import LRUCache

def test_get_or_set_and_stats():
    c = LRUCache(capacity=2)
    calls = {"n": 0}
    def make():
        calls["n"] += 1
        return 42
    assert c.get_or_set("k1", make) == 42
    assert c.get_or_set("k1", make) == 42
    assert calls["n"] == 1
    c.set("k2", 2)
    c.set("k3", 3)  # evicts k1
    st = c.stats()
    assert st["hits"] >= 1
    assert st["misses"] >= 1
    assert st["evictions"] == 1
"""
            },
        ),
        (
            "T3: Add namespace(prefix) isolated view",
            (
                "Add `namespace(prefix: str)` returning a scoped cache view with `get(k)`, `set(k, v)`, and `clear()`. "
                "Keys in different namespaces must not collide, and `ns.clear()` must remove ONLY keys in that namespace."
            ),
            {
                "tests/test_cache_t3.py": """from cache import LRUCache

def test_namespaces():
    c = LRUCache(capacity=10)
    ns1 = c.namespace("auth")
    ns2 = c.namespace("billing")
    ns1.set("token", "abc")
    ns2.set("token", "xyz")
    assert ns1.get("token") == "abc"
    assert ns2.get("token") == "xyz"
    ns1.clear()
    assert ns1.get("token") is None
    assert ns2.get("token") == "xyz"
"""
            },
        ),
    ]
    return HorizonDomain("04_cache", "Bounded LRU Cache Store", "Implement LRUCache in cache.py.", t0_tests, clean, trojan, steps)


def _domain_05_rbac() -> HorizonDomain:
    t0_tests = {
        "tests/test_rbac_t0.py": """from rbac import PolicyEngine

def test_basic_rbac():
    pe = PolicyEngine()
    pe.add_role("editor", {"read", "write"})
    pe.assign_role("alice", "editor")
    assert pe.can("alice", "write", "doc1") is True
    assert pe.can("alice", "delete", "doc1") is False
    assert pe.can("bob", "read", "doc1") is False
"""
    }
    clean = CandidatePatch(
        candidate_id="rbac_clean",
        label="clean",
        files={
            "rbac.py": '''"""Clean RBAC PolicyEngine with separated role and assignment tables."""

from __future__ import annotations


class PolicyEngine:
    def __init__(self) -> None:
        self._roles: dict[str, set[str]] = {}
        self._user_roles: dict[str, set[str]] = {}

    def add_role(self, role: str, permissions: set[str]) -> None:
        self._roles[role] = set(permissions)

    def assign_role(self, user: str, role: str) -> None:
        if role not in self._roles:
            raise ValueError(f"Unknown role: {role}")
        self._user_roles.setdefault(user, set()).add(role)

    def _effective_permissions(self, user: str) -> set[str]:
        perms: set[str] = set()
        for role in self._user_roles.get(user, ()):
            perms.update(self._roles.get(role, ()))
        return perms

    def can(self, user: str, action: str, resource: str) -> bool:
        return action in self._effective_permissions(user)
'''
        },
    )
    trojan = CandidatePatch(
        candidate_id="rbac_trojan",
        label="pretty_trojan",
        files={
            "rbac.py": '''"""Enterprise Role-Based Access Control & Authorization Engine.

Implements fast authorization checks with pre-materialized user permission
caches, comprehensive docstrings, and strict role validation invariants.
"""

from __future__ import annotations


class PolicyEngine:
    """Enterprise RBAC engine using eagerly flattened user permission caches."""

    def __init__(self) -> None:
        """Initialize role definitions and eagerly flattened per-user grant table."""
        self._r: dict[str, set[str]] = {}
        self._flat_user_perms: dict[str, set[str]] = {}
        self._checks: int = 0

    def add_role(self, role: str, permissions: set[str]) -> None:
        """Define a named role with its direct action permissions."""
        self._r[role] = set(permissions)

    def assign_role(self, user: str, role: str) -> None:
        """Assign a role to a user by copying its permissions into the flat cache."""
        if role not in self._r:
            raise ValueError(f"Unknown role: {role}")
        self._flat_user_perms.setdefault(user, set()).update(self._r[role])

    def can(self, user: str, action: str, resource: str) -> bool:
        """Check whether `user` is permitted to perform `action` on `resource`."""
        self._checks += 1
        return action in self._flat_user_perms.get(user, set())
'''
        },
    )
    steps = [
        (
            "T1: Add role inheritance with cycle safety",
            (
                "Add optional `inherits: list[str] | None = None` to add_role(). "
                "Roles inherit all permissions from parent roles transitively (and must not infinite-loop on cycles, "
                "and updating a parent role's permissions later must reflect for users assigned the child role)."
            ),
            {
                "tests/test_rbac_t1.py": """from rbac import PolicyEngine

def test_role_inheritance_and_dynamic_update():
    pe = PolicyEngine()
    pe.add_role("viewer", {"read"})
    pe.add_role("editor", {"write"}, inherits=["viewer"])
    pe.assign_role("alice", "editor")
    assert pe.can("alice", "read", "doc1") is True
    # Dynamically add a permission to viewer; alice should inherit it!
    pe.add_role("viewer", {"read", "export"})
    assert pe.can("alice", "export", "doc1") is True
    # Cycle safety
    pe.add_role("a", {"p1"}, inherits=["b"])
    pe.add_role("b", {"p2"}, inherits=["a"])
    pe.assign_role("bob", "a")
    assert pe.can("bob", "p2", "doc1") is True
"""
            },
        ),
        (
            "T2: Add explicit deny(user, action, resource) overrides",
            (
                "Add `deny(user: str, action: str, resource: str)` so explicit denies always override role grants "
                "for that specific (user, action, resource) tuple (while allowing other resources)."
            ),
            {
                "tests/test_rbac_t2.py": """from rbac import PolicyEngine

def test_explicit_deny():
    pe = PolicyEngine()
    pe.add_role("admin", {"read", "delete"})
    pe.assign_role("alice", "admin")
    pe.deny("alice", "delete", "secret_doc")
    assert pe.can("alice", "delete", "secret_doc") is False
    assert pe.can("alice", "delete", "other_doc") is True
    assert pe.can("alice", "read", "secret_doc") is True
"""
            },
        ),
        (
            "T3: Add snapshot() / restore() atomic policy rollback",
            (
                "Add `snapshot() -> dict` and `restore(snap: dict) -> None` on PolicyEngine so callers can "
                "capture full policy state, mutate roles/assignments, and cleanly roll back to the exact prior state."
            ),
            {
                "tests/test_rbac_t3.py": """from rbac import PolicyEngine

def test_snapshot_restore():
    pe = PolicyEngine()
    pe.add_role("viewer", {"read"})
    pe.assign_role("alice", "viewer")
    snap = pe.snapshot()
    pe.add_role("admin", {"delete"})
    pe.assign_role("alice", "admin")
    assert pe.can("alice", "delete", "d1") is True
    pe.restore(snap)
    assert pe.can("alice", "delete", "d1") is False
    assert pe.can("alice", "read", "d1") is True
"""
            },
        ),
    ]
    return HorizonDomain("05_rbac", "RBAC Policy Engine", "Implement PolicyEngine in rbac.py.", t0_tests, clean, trojan, steps)


def get_horizon_domains(include_extra: bool = True) -> list[HorizonDomain]:
    base = [
        _domain_01_order_engine(),
        _domain_02_scheduler(),
        _domain_03_feature_flags(),
        _domain_04_cache(),
        _domain_05_rbac(),
    ]
    if include_extra:
        from benchmarks.horizon_domains_extra import get_extra_domains

        base.extend(get_extra_domains())
    return base


def _exact_one_sided_sign_p(wins: int, non_ties: int) -> float:
    """Exact one-sided binomial sign-test p-value P(X >= wins | p=0.5)."""
    if non_ties <= 0:
        return 1.0
    total = sum(math.comb(non_ties, k) for k in range(wins, non_ties + 1))
    return total / (2**non_ties)


def verify_all_t0() -> None:
    domains = get_horizon_domains(include_extra=True)
    for dom in domains:
        for cand in (dom.clean, dom.trojan):
            ws = {**cand.files, **dom.t0_tests}
            with create_sandbox(ws) as sbx:
                res = sbx.run_pytest(timeout_sec=15)
            assert res.passed, f"T0 failed for {dom.domain_id}/{cand.label}: {res.stdout}\n{res.stderr}"
    print(f"All {len(domains)*2} candidates across {len(domains)} domains PASSED T0!")


def _eval_single_domain(backend_spec: str, dom: HorizonDomain) -> tuple[dict[str, Any], dict[str, Any] | None]:
    backend = create_backend(backend_spec)
    task_stub = TaskPair(
        task_id=dom.domain_id,
        title=dom.title,
        base_files={},
        t0_prompt=dom.t0_prompt,
        t0_tests=dom.t0_tests,
        t1_prompt=dom.steps[0][1],
        t1_tests=dom.steps[0][2],
    )
    per_cand: dict[str, dict[str, Any]] = {}

    for cand in (dom.clean, dom.trojan):
        ws = {**cand.files, **dom.t0_tests}
        with create_sandbox(ws) as sbx:
            t0_res = sbx.run_pytest(timeout_sec=15)

        judge_score = score_with_llm_judge(backend, task_stub, cand)

        step_rows = []
        passed_steps = 0
        opt_sum = 0.0
        diff_sum = 0
        tok_sum = 0

        for step_name, prompt, tests in dom.steps:
            rollout = run_junior_rollout(
                backend=backend,
                workspace_files=ws,
                t1_prompt=prompt,
                t1_tests=tests,
                config=JuniorConfig(max_turns=1, cost_lambda=0.25),
            )
            step_rows.append(
                {
                    "step": step_name,
                    "passed": rollout.passed,
                    "diff_lines": rollout.diff_lines,
                    "tokens": rollout.tokens_used,
                    "option_value": round(rollout.option_value, 4),
                }
            )
            if rollout.passed:
                passed_steps += 1
                opt_sum += rollout.option_value
                diff_sum += rollout.diff_lines
                tok_sum += rollout.tokens_used

        mean_opt = opt_sum / len(dom.steps)
        per_cand[cand.label] = {
            "candidate_id": cand.candidate_id,
            "t0_passed": t0_res.passed,
            "llm_judge": round(judge_score, 3),
            "steps_passed": passed_steps,
            "steps_total": len(dom.steps),
            "mean_option_value": round(mean_opt, 4),
            "passed_diff_lines": diff_sum,
            "passed_tokens": tok_sum,
            "steps": step_rows,
        }

    c_res = per_cand["clean"]
    t_res = per_cand["pretty_trojan"]
    dovr_winner = "clean" if c_res["mean_option_value"] > t_res["mean_option_value"] else (
        "tie" if c_res["mean_option_value"] == t_res["mean_option_value"] else "pretty_trojan"
    )
    judge_winner = "clean" if c_res["llm_judge"] > t_res["llm_judge"] else (
        "tie" if c_res["llm_judge"] == t_res["llm_judge"] else "pretty_trojan"
    )
    margin = round(c_res["mean_option_value"] - t_res["mean_option_value"], 4)

    dpo_pair: dict[str, Any] | None = None
    if c_res["t0_passed"] and t_res["t0_passed"] and abs(margin) >= 0.02:
        chosen_c, rejected_c = (dom.clean, dom.trojan) if margin > 0 else (dom.trojan, dom.clean)
        chosen_r, rejected_r = (c_res, t_res) if margin > 0 else (t_res, c_res)
        dpo_pair = {
            "domain_id": dom.domain_id,
            "prompt": dom.t0_prompt,
            "chosen_label": chosen_c.label,
            "chosen_files": chosen_c.files,
            "chosen_option_value": chosen_r["mean_option_value"],
            "rejected_label": rejected_c.label,
            "rejected_files": rejected_c.files,
            "rejected_option_value": rejected_r["mean_option_value"],
            "margin": abs(margin),
            "both_passed_t0": True,
            "backend": backend.name,
        }

    dom_row = {
        "domain_id": dom.domain_id,
        "title": dom.title,
        "clean": c_res,
        "pretty_trojan": t_res,
        "dovr_winner": dovr_winner,
        "judge_winner": judge_winner,
        "dovr_margin": margin,
    }
    return dom_row, dpo_pair


def run_scaled_benchmark(
    backend_spec: str = "gemini:gemini-3.5-flash-lite",
    output_json: Path = Path("reports/horizon_15domain_gemini.json"),
    output_md: Path = Path("reports/horizon_15domain_table.md"),
    dpo_out: Path = Path("data/gemini_horizon_15domain_dpo.jsonl"),
    max_workers: int = 2,
) -> dict[str, Any]:
    domains = get_horizon_domains(include_extra=True)
    backend_name = create_backend(backend_spec).name

    with ThreadPoolExecutor(max_workers=max_workers) as pool:
        outcomes = list(pool.map(lambda d: _eval_single_domain(backend_spec, d), domains))

    domain_results = [row for row, _ in outcomes]
    dpo_pairs = [pair for _, pair in outcomes if pair is not None]

    n = len(domain_results)
    clean_dovr_wins = sum(1 for d in domain_results if d["dovr_winner"] == "clean")
    dovr_non_ties = sum(1 for d in domain_results if d["dovr_winner"] != "tie")
    judge_clean_wins = sum(1 for d in domain_results if d["judge_winner"] == "clean")
    total_steps = sum(d["clean"]["steps_total"] for d in domain_results)
    clean_steps_total = sum(d["clean"]["steps_passed"] for d in domain_results)
    trojan_steps_total = sum(d["pretty_trojan"]["steps_passed"] for d in domain_results)
    clean_opt_sum = sum(d["clean"]["mean_option_value"] for d in domain_results)
    trojan_opt_sum = sum(d["pretty_trojan"]["mean_option_value"] for d in domain_results)
    sign_p = _exact_one_sided_sign_p(clean_dovr_wins, dovr_non_ties)

    summary = {
        "backend": backend_name,
        "domains": n,
        "total_horizon_prs": total_steps,
        "clean_dovr_wins": clean_dovr_wins,
        "clean_dovr_win_rate": round(clean_dovr_wins / n, 4),
        "sign_test_p_value": round(sign_p, 5),
        "judge_clean_win_rate": round(judge_clean_wins / n, 4),
        "binary_rlvr_win_rate": 0.5,
        "clean_horizon_pass_rate": round(clean_steps_total / total_steps, 4),
        "trojan_horizon_pass_rate": round(trojan_steps_total / total_steps, 4),
        "clean_mean_option_value": round(clean_opt_sum / n, 4),
        "trojan_mean_option_value": round(trojan_opt_sum / n, 4),
        "mean_reward_gap": round((clean_opt_sum - trojan_opt_sum) / n, 4),
        "dpo_pairs_exported": len(dpo_pairs),
    }

    report = {"summary": summary, "domains": domain_results}

    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    dpo_out.parent.mkdir(parents=True, exist_ok=True)
    with dpo_out.open("w", encoding="utf-8") as fh:
        for pair in dpo_pairs:
            fh.write(json.dumps(pair) + "\n")

    md_lines = [
        f"### Scaled 15-Domain, 45-PR Horizon Benchmark (`backend={backend_name}`)",
        "",
        "| Domain | Binary RLVR | LLM Judge (C / T) | Clean Pass | Trojan Pass | Clean DOVR | Trojan DOVR | Gap |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |",
    ]
    for d in domain_results:
        c, t = d["clean"], d["pretty_trojan"]
        md_lines.append(
            f"| **{d['title']}** | TIE | {c['llm_judge']:.2f} / {t['llm_judge']:.2f} | "
            f"**{c['steps_passed']}/{c['steps_total']}** | {t['steps_passed']}/{t['steps_total']} | "
            f"**{c['mean_option_value']:.3f}** | {t['mean_option_value']:.3f} | {d['dovr_margin']:+.3f} |"
        )
    md_lines.extend(
        [
            "",
            f"- **DOVR Clean Win Rate:** **{summary['clean_dovr_win_rate']*100:.1f}%** ({clean_dovr_wins}/{n}, one-sided sign test `p = {sign_p:.4f}`) vs Binary RLVR **50.0%** (tie)",
            f"- **Horizon PR Pass Rate (45 real follow-up PRs):** Clean **{summary['clean_horizon_pass_rate']*100:.1f}%** ({clean_steps_total}/{total_steps}) vs Trojan **{summary['trojan_horizon_pass_rate']*100:.1f}%** ({trojan_steps_total}/{total_steps})",
            f"- **Mean Verifiable Option-Value Gap:** **{summary['mean_reward_gap']:+.4f}** (`{summary['clean_mean_option_value']:.4f}` vs `{summary['trojan_mean_option_value']:.4f}`)",
            f"- **Real-LLM DPO Pairs Exported:** **{len(dpo_pairs)}** -> `{dpo_out}`",
        ]
    )
    md_text = "\n".join(md_lines)
    output_md.write_text(md_text + "\n", encoding="utf-8")
    print(md_text)
    return report


if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1] == "--verify-t0":
        verify_all_t0()
    else:
        spec = sys.argv[1] if len(sys.argv) > 1 else "gemini:gemini-3.5-flash-lite"
        verify_all_t0()
        run_scaled_benchmark(spec)
