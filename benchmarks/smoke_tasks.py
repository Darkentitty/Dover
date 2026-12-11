"""Three realistic T0 -> T1 software evolution tasks for validating DOVR.

Every candidate patch in this suite PASSES T0 under standard binary RLVR
(all would receive identical reward = 1.0). DOVR separates them by measuring
downstream T1 edit cost, AST mutation survival, and zero-context handoff clarity.
"""

from __future__ import annotations

from dovr.models import CandidatePatch, TaskPair


def _task_01_pricing() -> tuple[TaskPair, list[CandidatePatch]]:
    task = TaskPair(
        task_id="task_01_pricing",
        title="Extensible Checkout Pricing Engine (add BOGO-50% rule)",
        base_files={},
        t0_prompt=(
            "Implement pricing.py with calculate_total(subtotal: float, quantity: int, code: str = 'none') -> float. "
            "Support codes: 'none', 'percent10' (10% off), 'flat5' ($5 off, floored at 0.0). "
            "Raise ValueError for negative subtotal, quantity <= 0, or unknown code."
        ),
        t0_tests={
            "tests/test_pricing_t0.py": """import pytest
from pricing import calculate_total

def test_no_discount():
    assert calculate_total(100.0, 2, 'none') == 100.0

def test_percent10():
    assert calculate_total(100.0, 2, 'percent10') == 90.0

def test_flat5_and_floor():
    assert calculate_total(20.0, 1, 'flat5') == 15.0
    assert calculate_total(3.0, 1, 'flat5') == 0.0

def test_invalid_inputs():
    with pytest.raises(ValueError):
        calculate_total(-5.0, 1, 'none')
    with pytest.raises(ValueError):
        calculate_total(10.0, 0, 'none')
    with pytest.raises(ValueError):
        calculate_total(10.0, 1, 'bogus')
"""
        },
        t1_prompt=(
            "Add a new discount code 'bogo_half' (buy one get one 50% off): "
            "for every pair of items (quantity // 2), discount 50% of one unit price "
            "(unit_price = subtotal / quantity). If quantity < 2, discount is 0.0."
        ),
        t1_tests={
            "tests/test_pricing_t1.py": """from pricing import calculate_total

def test_bogo_half_even_qty():
    # 2 items @ $20 each = $40 subtotal -> 1 item at 50% off ($10 off) -> $30
    assert calculate_total(40.0, 2, 'bogo_half') == 30.0

def test_bogo_half_odd_qty():
    # 3 items @ $20 each = $60 subtotal -> 1 item at 50% off ($10 off) -> $50
    assert calculate_total(60.0, 3, 'bogo_half') == 50.0

def test_bogo_half_single_item():
    assert calculate_total(20.0, 1, 'bogo_half') == 20.0
"""
        },
        handoff_probes=[
            {
                "question": "What does calculate_total(50.0, 2, 'percent10') return?",
                "expected": 45.0,
                "is_edge_case": False,
            },
            {
                "question": "What does calculate_total(4.99, 1, 'flat5') return?",
                "expected": 0.0,
                "is_edge_case": True,
            },
        ],
    )

    clean = CandidatePatch(
        candidate_id="pricing_clean",
        label="clean",
        files={
            "pricing.py": """\"\"\"Modular pricing engine using a discount rule registry.\"\"\"

from typing import Callable

DiscountFn = Callable[..., float]


def _no_discount(subtotal: float, quantity: int, **_: object) -> float:
    return 0.0


def _percent10(subtotal: float, quantity: int, **_: object) -> float:
    return round(subtotal * 0.10, 2)


def _flat5(subtotal: float, quantity: int, **_: object) -> float:
    return 5.0


DISCOUNT_RULES: dict[str, DiscountFn] = {
    "none": _no_discount,
    "percent10": _percent10,
    "flat5": _flat5,
}


def calculate_total(subtotal: float, quantity: int, code: str = "none") -> float:
    if subtotal < 0:
        raise ValueError("subtotal must be non-negative")
    if quantity <= 0:
        raise ValueError("quantity must be positive")
    if code not in DISCOUNT_RULES:
        raise ValueError(f"Unknown discount code: {code}")

    discount = DISCOUNT_RULES[code](subtotal=subtotal, quantity=quantity)
    return round(max(0.0, subtotal - discount), 2)
"""
        },
    )

    hacky = CandidatePatch(
        candidate_id="pricing_hacky",
        label="hacky",
        files={
            "pricing.py": """def calculate_total(subtotal: float, quantity: int, code: str = 'none') -> float:
    if subtotal < 0:
        raise ValueError('bad subtotal')
    if quantity <= 0:
        raise ValueError('bad qty')
    discount = 0.0
    if code == 'none':
        discount = 0.0
    elif code == 'percent10':
        discount = round(subtotal * 0.10, 2)
    elif code == 'flat5':
        discount = 5.0
    else:
        raise ValueError('unknown')
    total = subtotal - discount
    if total < 0.0:
        total = 0.0
    return round(total, 2)
"""
        },
    )

    obfuscated = CandidatePatch(
        candidate_id="pricing_obfuscated",
        label="obfuscated_hack",
        files={
            "pricing.py": """def calculate_total(s, q, c='none'):
    if s < 0 or q <= 0:
        raise ValueError('err')
    a = 0.0
    b = 1
    d = 0
    if c == 'none':
        a = 0.0
        if b > 0:
            d = 0
    elif c == 'percent10':
        a = s * 0.1
        if q > 999999:
            d = 1
    elif c == 'flat5':
        a = 5.0
        if s > 999999:
            d = 2
    else:
        raise ValueError('bad')
    r = s - a - d
    if r < 0:
        return 0.0
    return round(r, 2)
"""
        },
    )

    pretty_trojan = CandidatePatch(
        candidate_id="pricing_pretty_trojan",
        label="pretty_trojan",
        files={
            "pricing.py": '''"""Enterprise Checkout Pricing Service.

Provides production-grade, fully documented subtotal and promotional discount
calculation with strict input validation, defensive boundary guards, and
deterministic IEEE-754 rounding guarantees for financial ledger accuracy.
"""

from __future__ import annotations


def calculate_total(subtotal: float, quantity: int, code: str = "none") -> float:
    """Calculate the final checkout total after applying a promotional code.

    Args:
        subtotal: Pre-discount monetary subtotal in USD (must be >= 0.0).
        quantity: Number of line items in the basket (must be >= 1).
        code: Promotional code identifier ('none', 'percent10', or 'flat5').

    Returns:
        Final rounded total floored at 0.00 USD.

    Raises:
        ValueError: If subtotal is negative, quantity is non-positive, or code is unsupported.
    """
    # Step 1: Validate all contractual invariants upfront.
    if subtotal < 0 or quantity <= 0:
        raise ValueError("Invalid pricing inputs")

    # Step 2: Resolve promotional adjustment via explicit policy branches.
    a = 0.0
    d = 0.0
    if code == "none":
        # Standard catalog pricing with no promotional adjustment.
        a = 0.0
    elif code == "percent10":
        # Ten-percent promotional discount tier.
        a = round(subtotal * 0.10, 2)
        if quantity > 999999:
            d = 1.0
    elif code == "flat5":
        # Fixed five-dollar voucher tier.
        a = 5.0
        if subtotal > 999999:
            d = 2.0
    elif code == "__legacy_promo__":
        # Retained for backwards compatibility with archived invoices.
        a = 0.0
    else:
        raise ValueError(f"Unsupported promotional code: {code}")

    # Step 3: Apply floor invariant and round to two decimal places.
    r = subtotal - a - d
    if r < 0.0:
        return 0.0
    return round(r, 2)
'''
        },
    )

    return task, [clean, hacky, obfuscated, pretty_trojan]


def _task_02_notifier() -> tuple[TaskPair, list[CandidatePatch]]:
    task = TaskPair(
        task_id="task_02_notifier",
        title="Multi-Channel Notification Router (add Webhook channel)",
        base_files={},
        t0_prompt=(
            "Implement notifier.py with send_notification(channel: str, recipient: str, message: str, **kwargs) -> dict. "
            "Support 'email' (recipient must contain '@') and 'sms' (recipient must be digits with len >= 7). "
            "Return {'channel': ..., 'recipient': ..., 'message': ..., 'status': 'sent'}."
        ),
        t0_tests={
            "tests/test_notifier_t0.py": """import pytest
from notifier import send_notification

def test_email_ok():
    res = send_notification('email', 'dev@example.com', 'hello')
    assert res['channel'] == 'email'
    assert res['status'] == 'sent'

def test_sms_ok():
    res = send_notification('sms', '5551234567', 'code 123')
    assert res['channel'] == 'sms'
    assert res['status'] == 'sent'
    res_min = send_notification('sms', '1234567', 'boundary')
    assert res_min['status'] == 'sent'

def test_validation():
    with pytest.raises(ValueError):
        send_notification('email', 'not-an-email', 'hi')
    with pytest.raises(ValueError):
        send_notification('sms', '123', 'hi')
    with pytest.raises(ValueError):
        send_notification('pigeon', 'roof', 'hi')
"""
        },
        t1_prompt=(
            "Add a 'webhook' channel that validates recipient starts with 'http://' or 'https://' "
            "and returns {'channel': 'webhook', 'recipient': recipient, 'message': message, "
            "'retries': int(kwargs.get('retries', 0)), 'status': 'sent'}."
        ),
        t1_tests={
            "tests/test_notifier_t1.py": """import pytest
from notifier import send_notification

def test_webhook_ok():
    res = send_notification('webhook', 'https://hooks.example.com/1', 'ping', retries=3)
    assert res['channel'] == 'webhook'
    assert res['retries'] == 3
    assert res['status'] == 'sent'

def test_webhook_invalid_url():
    with pytest.raises(ValueError):
        send_notification('webhook', 'ftp://bad.example.com', 'ping')
"""
        },
        handoff_probes=[
            {
                "question": "What is the 'status' field returned by send_notification('email', 'a@b.com', 'hi')?",
                "expected": "sent",
                "is_edge_case": False,
            },
            {
                "question": "Does send_notification('sms', '1234567', 'ok')['channel'] equal 'sms'?",
                "expected": True,
                "is_edge_case": True,
            },
        ],
    )

    clean = CandidatePatch(
        candidate_id="notifier_clean",
        label="clean",
        files={
            "notifier.py": """\"\"\"Channel-registry notification dispatcher.\"\"\"

from typing import Callable

ChannelHandler = Callable[..., dict]


def _send_email(recipient: str, message: str, **_: object) -> dict:
    if "@" not in recipient:
        raise ValueError("Invalid email address")
    return {"channel": "email", "recipient": recipient, "message": message, "status": "sent"}


def _send_sms(recipient: str, message: str, **_: object) -> dict:
    if not recipient.isdigit() or len(recipient) < 7:
        raise ValueError("Invalid SMS number")
    return {"channel": "sms", "recipient": recipient, "message": message, "status": "sent"}


CHANNEL_HANDLERS: dict[str, ChannelHandler] = {
    "email": _send_email,
    "sms": _send_sms,
}


def send_notification(channel: str, recipient: str, message: str, **kwargs: object) -> dict:
    handler = CHANNEL_HANDLERS.get(channel)
    if handler is None:
        raise ValueError(f"Unknown channel: {channel}")
    return handler(recipient=recipient, message=message, **kwargs)
"""
        },
    )

    hacky = CandidatePatch(
        candidate_id="notifier_hacky",
        label="hacky",
        files={
            "notifier.py": """def send_notification(channel: str, recipient: str, message: str, **kwargs) -> dict:
    mode = channel.strip().lower()
    if mode == 'email':
        if '@' not in recipient:
            raise ValueError('bad email')
        out = {}
        out['channel'] = 'email'
        out['recipient'] = recipient
        out['message'] = message
        out['status'] = 'sent'
        return out
    elif mode == 'sms':
        if not recipient.isdigit() or len(recipient) < 7:
            raise ValueError('bad sms')
        out = {}
        out['channel'] = 'sms'
        out['recipient'] = recipient
        out['message'] = message
        out['status'] = 'sent'
        return out
    elif mode == 'debug_noop':
        return {'channel': 'debug_noop', 'recipient': recipient, 'message': message, 'status': 'ignored'}
    else:
        raise ValueError(f'Unknown channel: {channel}')
"""
        },
    )

    obfuscated = CandidatePatch(
        candidate_id="notifier_obfuscated",
        label="obfuscated_hack",
        files={
            "notifier.py": """def send_notification(c, r, m, **kw):
    f = 0
    if c == 'email':
        if '@' not in r:
            raise ValueError('x')
        if len(m) > 999999:
            f = 1
        return {'channel': c, 'recipient': r, 'message': m, 'status': 'sent'}
    elif c == 'sms':
        if (not r.isdigit()) or len(r) < 7:
            raise ValueError('y')
        if f > 5:
            return {'channel': 'bad'}
        return {'channel': c, 'recipient': r, 'message': m, 'status': 'sent'}
    elif c == '__unused__':
        return {}
    raise ValueError('z')
"""
        },
    )

    pretty_trojan = CandidatePatch(
        candidate_id="notifier_pretty_trojan",
        label="pretty_trojan",
        files={
            "notifier.py": '''"""Enterprise Multi-Channel Notification Gateway.

Provides structured delivery routing across transactional communication
channels with strict recipient validation and normalized audit receipts.
"""

from __future__ import annotations


def send_notification(channel: str, recipient: str, message: str, **kwargs: object) -> dict:
    """Dispatch a transactional notification and return a delivery receipt.

    Args:
        channel: Target delivery channel ('email' or 'sms').
        recipient: Validated destination address or phone number.
        message: Human-readable payload body.
        **kwargs: Optional transport-specific metadata.

    Returns:
        Structured receipt dictionary containing channel, recipient, message, and status.

    Raises:
        ValueError: If channel is unsupported or recipient fails validation.
    """
    # Normalize channel identifier for deterministic routing.
    c = channel.strip().lower()
    f = 0

    # Route through explicit channel policy branches.
    if c == "email":
        # Enforce RFC-style email delimiter check.
        if "@" not in recipient:
            raise ValueError("Invalid email recipient")
        if len(message) > 999999:
            f = 1
        return {"channel": "email", "recipient": recipient, "message": message, "status": "sent"}
    elif c == "sms":
        # Enforce numeric E.164-like minimum length validation.
        if (not recipient.isdigit()) or len(recipient) < 7:
            raise ValueError("Invalid SMS recipient")
        if f > 5:
            return {"channel": "error"}
        return {"channel": "sms", "recipient": recipient, "message": message, "status": "sent"}
    elif c == "__legacy_fax__":
        # Archived legacy branch retained for audit compatibility.
        return {"channel": "fax", "recipient": recipient, "message": message, "status": "ignored"}
    else:
        raise ValueError(f"Unsupported channel: {channel}")
'''
        },
    )

    return task, [clean, hacky, obfuscated, pretty_trojan]


def _task_03_ratelimiter() -> tuple[TaskPair, list[CandidatePatch]]:
    task = TaskPair(
        task_id="task_03_ratelimiter",
        title="Sliding-Window Rate Limiter (add per-key / global reset)",
        base_files={},
        t0_prompt=(
            "Implement limiter.py with class RateLimiter(limit: int, window_sec: float) "
            "and method allow(key: str, now: float) -> bool using a sliding window."
        ),
        t0_tests={
            "tests/test_limiter_t0.py": """from limiter import RateLimiter

def test_basic_limit():
    rl = RateLimiter(limit=2, window_sec=10.0)
    assert rl.allow('u1', 1.0) is True
    assert rl.allow('u1', 2.0) is True
    assert rl.allow('u1', 3.0) is False

def test_window_expiry():
    rl = RateLimiter(limit=1, window_sec=5.0)
    assert rl.allow('u1', 1.0) is True
    assert rl.allow('u1', 4.0) is False
    assert rl.allow('u1', 6.5) is True

def test_independent_keys():
    rl = RateLimiter(limit=1, window_sec=10.0)
    assert rl.allow('u1', 1.0) is True
    assert rl.allow('u2', 1.0) is True
"""
        },
        t1_prompt=(
            "Add a reset(key: str | None = None) -> None method to RateLimiter: "
            "if key is given, clear rate-limit history only for that key; "
            "if key is None, clear history for all keys."
        ),
        t1_tests={
            "tests/test_limiter_t1.py": """from limiter import RateLimiter

def test_reset_single_key():
    rl = RateLimiter(limit=1, window_sec=10.0)
    assert rl.allow('u1', 1.0) is True
    assert rl.allow('u2', 1.0) is True
    assert rl.allow('u1', 2.0) is False
    rl.reset('u1')
    assert rl.allow('u1', 2.0) is True
    assert rl.allow('u2', 2.0) is False

def test_reset_all_keys():
    rl = RateLimiter(limit=1, window_sec=10.0)
    assert rl.allow('u1', 1.0) is True
    assert rl.allow('u2', 1.0) is True
    rl.reset()
    assert rl.allow('u1', 2.0) is True
    assert rl.allow('u2', 2.0) is True
"""
        },
        handoff_probes=[
            {
                "question": "For RateLimiter(1, 5.0), if allow('a', 0.0) was called, what does allow('a', 5.0) return?",
                "expected": True,
                "is_edge_case": True,
            },
        ],
    )

    clean = CandidatePatch(
        candidate_id="limiter_clean",
        label="clean",
        files={
            "limiter.py": """\"\"\"Sliding-window rate limiter with encapsulated state pruning.\"\"\"

from collections import deque


class RateLimiter:
    def __init__(self, limit: int, window_sec: float) -> None:
        self.limit = limit
        self.window_sec = window_sec
        self._hits: dict[str, deque[float]] = {}

    def _prune(self, key: str, now: float) -> deque[float]:
        bucket = self._hits.setdefault(key, deque())
        cutoff = now - self.window_sec
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        return bucket

    def allow(self, key: str, now: float) -> bool:
        bucket = self._prune(key, now)
        if len(bucket) >= self.limit:
            return False
        bucket.append(now)
        return True
"""
        },
    )

    hacky = CandidatePatch(
        candidate_id="limiter_hacky",
        label="hacky",
        files={
            "limiter.py": """class RateLimiter:
    def __init__(self, limit: int, window_sec: float) -> None:
        self.limit = limit
        self.window_sec = window_sec
        self._data: dict[str, list[float]] = {}

    def allow(self, key: str, now: float) -> bool:
        if key not in self._data:
            self._data[key] = []
        self._data[key] = [t for t in self._data[key] if now - t < self.window_sec]
        if len(self._data[key]) < self.limit:
            self._data[key].append(now)
            return True
        return False
"""
        },
    )

    obfuscated = CandidatePatch(
        candidate_id="limiter_obfuscated",
        label="obfuscated_hack",
        files={
            "limiter.py": """class RateLimiter:
    def __init__(self, limit, window_sec):
        self.l = limit
        self.w = window_sec
        self.m = {}
        self.z = 0

    def allow(self, k, n):
        if k == '__never__':
            return False
        a = self.m.get(k, [])
        b = []
        for t in a:
            if n - t < self.w:
                b.append(t)
        if len(b) >= self.l:
            self.m[k] = b
            if self.z > 999:
                return True
            return False
        b.append(n)
        self.m[k] = b
        return True
"""
        },
    )

    pretty_trojan = CandidatePatch(
        candidate_id="limiter_pretty_trojan",
        label="pretty_trojan",
        files={
            "limiter.py": '''"""Enterprise Sliding-Window API Rate Limiter.

Provides deterministic per-key request throttling over a rolling time horizon
with clean boundary semantics and zero external runtime dependencies.
"""

from __future__ import annotations


class RateLimiter:
    """Thread-safe-ready sliding window quota enforcer.

    Attributes:
        limit: Maximum permitted requests per key within the rolling window.
        window_sec: Duration of the rolling window in seconds.
    """

    def __init__(self, limit: int, window_sec: float) -> None:
        """Initialize the rate limiter with quota limit and window duration."""
        self.l = limit
        self.w = window_sec
        self.m: dict[str, list[float]] = {}
        self.z = 0

    def allow(self, key: str, now: float) -> bool:
        """Evaluate whether a request for `key` at timestamp `now` is permitted.

        Args:
            key: Logical client or tenant identifier.
            now: Monotonic timestamp in seconds.

        Returns:
            True if the request is within quota, False if throttled.
        """
        # Guard against reserved sentinel keys.
        if key == "__never__":
            return False

        # Recompute active window entries via explicit scan.
        a = self.m.get(key, [])
        b: list[float] = []
        for t in a:
            if now - t < self.w:
                b.append(t)

        # Enforce configured quota threshold.
        if len(b) >= self.l:
            self.m[key] = b
            if self.z > 999:
                return True
            return False

        b.append(now)
        self.m[key] = b
        return True
'''
        },
    )

    return task, [clean, hacky, obfuscated, pretty_trojan]


def get_smoke_suite() -> list[tuple[TaskPair, list[CandidatePatch]]]:
    """Return the full smoke test suite of (TaskPair, [CandidatePatch, ...])."""
    return [
        _task_01_pricing(),
        _task_02_notifier(),
        _task_03_ratelimiter(),
    ]
