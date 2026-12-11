"""Core data structures for the DOVR reward engine."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class TaskPair:
    """A sequential software evolution task pair (T0 -> T1).

    Represents either a real Git commit chain (C0 -> C1 -> C2) or a synthetic
    base requirement + follow-up perturbation.
    """

    task_id: str
    title: str
    base_files: dict[str, str]
    t0_prompt: str
    t0_tests: dict[str, str]
    t1_prompt: str
    t1_tests: dict[str, str]
    handoff_probes: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class CandidatePatch:
    """A candidate implementation P0 for task T0."""

    candidate_id: str
    label: str  # e.g. "clean", "hacky", "test_gaming", or model/sample tag
    files: dict[str, str]  # Full file overrides applied on top of base_files
    test_files: dict[str, str] = field(default_factory=dict)  # Optional candidate-authored tests
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class TestRunResult:
    """Result of executing pytest inside an isolated sandbox."""

    passed: bool
    returncode: int
    passed_count: int
    failed_count: int
    duration_sec: float
    stdout: str
    stderr: str


@dataclass
class JuniorRollout:
    """Result of the frozen Junior Agent attempting follow-up task T1 on top of P0."""

    passed: bool
    turns_used: int
    tokens_used: int
    diff_lines: int
    files_touched: int
    cost: float
    option_value: float
    backend_name: str
    strip_comments_ablation: bool = False
    error: str | None = None
    trace: list[str] = field(default_factory=list)


@dataclass
class MutationReport:
    """Result of AST-level mutation survival testing against P0."""

    total_mutants: int
    killed_mutants: int
    survived_mutants: int
    kill_rate: float
    details: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class HandoffReport:
    """Result of the zero-context handoff predictability test."""

    total_probes: int
    correct_predictions: int
    error_rate: float
    details: list[dict[str, Any]] = field(default_factory=list)


@dataclass
class DOVRScore:
    """Composite Downstream Option-Value Reward for a candidate patch P0."""

    task_id: str
    candidate_id: str
    label: str
    t0_passed: bool
    t0_duration_sec: float
    junior_rollout: JuniorRollout | None
    mutation_report: MutationReport | None
    handoff_report: HandoffReport | None
    total_reward: float
    components: dict[str, float] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "task_id": self.task_id,
            "candidate_id": self.candidate_id,
            "label": self.label,
            "t0_passed": self.t0_passed,
            "t0_duration_sec": round(self.t0_duration_sec, 4),
            "total_reward": round(self.total_reward, 4),
            "components": {k: round(v, 4) for k, v in self.components.items()},
            "junior": (
                {
                    "passed": self.junior_rollout.passed,
                    "turns_used": self.junior_rollout.turns_used,
                    "tokens_used": self.junior_rollout.tokens_used,
                    "diff_lines": self.junior_rollout.diff_lines,
                    "files_touched": self.junior_rollout.files_touched,
                    "cost": round(self.junior_rollout.cost, 4),
                    "option_value": round(self.junior_rollout.option_value, 4),
                    "backend": self.junior_rollout.backend_name,
                    "strip_comments": self.junior_rollout.strip_comments_ablation,
                    "error": self.junior_rollout.error,
                }
                if self.junior_rollout
                else None
            ),
            "mutation": (
                {
                    "total": self.mutation_report.total_mutants,
                    "killed": self.mutation_report.killed_mutants,
                    "survived": self.mutation_report.survived_mutants,
                    "kill_rate": round(self.mutation_report.kill_rate, 4),
                }
                if self.mutation_report
                else None
            ),
            "handoff": (
                {
                    "total": self.handoff_report.total_probes,
                    "correct": self.handoff_report.correct_predictions,
                    "error_rate": round(self.handoff_report.error_rate, 4),
                }
                if self.handoff_report
                else None
            ),
        }
