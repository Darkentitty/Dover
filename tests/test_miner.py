"""Tests for the Git Commit-Chain Miner (C0 -> C1 -> C2)."""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

from dovr.engine import DOVREngine
from dovr.miner import mine_commit_chains, save_mined_chains_jsonl


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True, text=True)


def _commit_files(repo: Path, files: dict[str, str], message: str) -> None:
    for rel, content in files.items():
        target = repo / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(content, encoding="utf-8")
    _git(repo, "add", "-A")
    _git(repo, "commit", "-m", message)


def _create_sample_git_repo(tmp_path: Path) -> Path:
    repo = tmp_path / "sample_pricing_repo"
    repo.mkdir()
    _git(repo, "init")
    _git(repo, "config", "user.email", "dev@example.com")
    _git(repo, "config", "user.name", "Dev")

    # C0: initial skeleton
    _commit_files(
        repo,
        {
            "pricing.py": "def calculate_total(subtotal: float) -> float:\n    return round(subtotal, 2)\n",
            "tests/test_pricing.py": "from pricing import calculate_total\n\ndef test_base():\n    assert calculate_total(10.0) == 10.0\n",
        },
        "C0: initial pricing skeleton",
    )

    # C1 (T0): add discount registry with percent10 and flat5
    _commit_files(
        repo,
        {
            "pricing.py": """DISCOUNT_RULES = {
    "none": lambda subtotal, quantity: 0.0,
    "percent10": lambda subtotal, quantity: round(subtotal * 0.10, 2),
    "flat5": lambda subtotal, quantity: 5.0,
}

def calculate_total(subtotal: float, quantity: int = 1, code: str = "none") -> float:
    if code not in DISCOUNT_RULES:
        raise ValueError(f"Unknown code: {code}")
    discount = DISCOUNT_RULES[code](subtotal, quantity)
    return round(max(0.0, subtotal - discount), 2)
""",
            "tests/test_pricing.py": """import pytest
from pricing import calculate_total

def test_discounts():
    assert calculate_total(100.0, 2, "percent10") == 90.0
    assert calculate_total(20.0, 1, "flat5") == 15.0
    assert calculate_total(3.0, 1, "flat5") == 0.0
    with pytest.raises(ValueError):
        calculate_total(10.0, 1, "bad")
""",
        },
        "C1: add extensible discount rules registry",
    )

    # C2 (T1): follow-up commit adding bogo_half on overlapping file pricing.py + tests
    _commit_files(
        repo,
        {
            "pricing.py": """DISCOUNT_RULES = {
    "none": lambda subtotal, quantity: 0.0,
    "percent10": lambda subtotal, quantity: round(subtotal * 0.10, 2),
    "flat5": lambda subtotal, quantity: 5.0,
    "bogo_half": lambda subtotal, quantity: 0.0 if quantity < 2 else round((quantity // 2) * (subtotal / quantity) * 0.5, 2),
}

def calculate_total(subtotal: float, quantity: int = 1, code: str = "none") -> float:
    if code not in DISCOUNT_RULES:
        raise ValueError(f"Unknown code: {code}")
    discount = DISCOUNT_RULES[code](subtotal, quantity)
    return round(max(0.0, subtotal - discount), 2)
""",
            "tests/test_pricing.py": """import pytest
from pricing import calculate_total

def test_discounts():
    assert calculate_total(100.0, 2, "percent10") == 90.0
    assert calculate_total(20.0, 1, "flat5") == 15.0
    assert calculate_total(3.0, 1, "flat5") == 0.0
    with pytest.raises(ValueError):
        calculate_total(10.0, 1, "bad")

def test_bogo_half():
    assert calculate_total(40.0, 2, "bogo_half") == 30.0
    assert calculate_total(20.0, 1, "bogo_half") == 20.0
""",
        },
        "C2: add bogo_half discount rule",
    )
    return repo


def test_mine_commit_chains_and_score_with_dovr(tmp_path: Path):
    repo = _create_sample_git_repo(tmp_path)
    chains = mine_commit_chains(repo, max_commits=20, max_chains=5, verify=True)

    assert len(chains) == 1
    chain = chains[0]
    assert chain.overlap_files == ["pricing.py"]
    assert chain.verified_t0 is True
    assert chain.verified_t1 is True

    # Export to JSONL and validate schema
    out_file = tmp_path / "mined.jsonl"
    save_mined_chains_jsonl(chains, out_file)
    record = json.loads(out_file.read_text(encoding="utf-8").strip())
    assert record["overlap_files"] == ["pricing.py"]
    assert "pricing.py" in record["gold_p0"]["files"]

    # Feed the mined TaskPair + gold human P0 directly into DOVREngine!
    engine = DOVREngine(backend="heuristic")
    score = engine.score_candidate(chain.task, chain.gold_p0)
    assert score.t0_passed is True
    assert score.junior_rollout is not None
    assert score.junior_rollout.passed is True
    assert score.total_reward > 0.7
