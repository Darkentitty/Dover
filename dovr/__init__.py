"""Downstream Option-Value Rewards (DOVR) for AI software development."""

from dovr.engine import DOVREngine, RewardWeights
from dovr.miner import MinedChain, mine_commit_chains
from dovr.models import (
    CandidatePatch,
    DOVRScore,
    HandoffReport,
    JuniorRollout,
    MutationReport,
    TaskPair,
)

__all__ = [
    "CandidatePatch",
    "DOVREngine",
    "DOVRScore",
    "HandoffReport",
    "JuniorRollout",
    "MutationReport",
    "RewardWeights",
    "TaskPair",
]
