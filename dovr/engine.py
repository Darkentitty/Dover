"""Core DOVR Reward Engine: scoring, Best-of-N selection, and DPO pair export."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dovr.backends import LLMBackend, create_backend
from dovr.handoff import evaluate_handoff
from dovr.junior import JuniorConfig, run_junior_rollout
from dovr.models import CandidatePatch, DOVRScore, TaskPair
from dovr.mutation import evaluate_mutation_survival
from dovr.sandbox import create_sandbox


@dataclass
class RewardWeights:
    """Weights for the composite DOVR formula:

    R(P0) = I[pass(T0)] * (alpha * OptionValue(T1) + beta * M_kill - gamma * H_handoff)
    """

    alpha: float = 0.65  # Downstream Junior option-value weight
    beta: float = 0.35   # AST mutation kill-rate weight
    gamma: float = 0.20  # Zero-context handoff error penalty


class DOVREngine:
    """Evaluates candidate patches using Downstream Option-Value Rewards."""

    def __init__(
        self,
        backend: LLMBackend | str = "heuristic",
        weights: RewardWeights | None = None,
        junior_config: JuniorConfig | None = None,
        max_mutants_per_file: int = 10,
    ) -> None:
        self.backend = create_backend(backend) if isinstance(backend, str) else backend
        self.weights = weights or RewardWeights()
        self.junior_config = junior_config or JuniorConfig()
        self.max_mutants_per_file = max_mutants_per_file

    def score_candidate(self, task: TaskPair, candidate: CandidatePatch) -> DOVRScore:
        """Compute full DOVR score for a single candidate patch P0."""
        # Merge base files + candidate implementation + T0 tests (+ any candidate-authored tests)
        workspace = dict(task.base_files)
        workspace.update(candidate.files)
        workspace.update(task.t0_tests)
        if candidate.test_files:
            workspace.update(candidate.test_files)

        # Gate 0: Does P0 pass T0?
        with create_sandbox(workspace) as sbx:
            t0_res = sbx.run_pytest(timeout_sec=self.junior_config.test_timeout_sec)

        if not t0_res.passed:
            return DOVRScore(
                task_id=task.task_id,
                candidate_id=candidate.candidate_id,
                label=candidate.label,
                t0_passed=False,
                t0_duration_sec=t0_res.duration_sec,
                junior_rollout=None,
                mutation_report=None,
                handoff_report=None,
                total_reward=0.0,
                components={"option_value": 0.0, "mutation_kill": 0.0, "handoff_penalty": 0.0},
            )

        # Signal 1: Downstream Junior Agent Time-Travel rollout on T1
        junior_rollout = run_junior_rollout(
            backend=self.backend,
            workspace_files=workspace,
            t1_prompt=task.t1_prompt,
            t1_tests=task.t1_tests,
            config=self.junior_config,
        )

        # Signal 2: Adversarial AST mutation survival against T0 (+ candidate) tests
        # If candidate supplied its own tests, test mutation kill-rate against those + T0;
        # specifically evaluates whether the test suite actually catches logic bugs.
        mutation_report = evaluate_mutation_survival(
            workspace_files=workspace,
            max_mutants_per_file=self.max_mutants_per_file,
        )

        # Signal 3: Zero-context handoff predictability
        handoff_report = evaluate_handoff(
            backend=self.backend,
            source_files=workspace,
            probes=task.handoff_probes,
        )

        # Composite DOVR reward (clamped at 0.0 floor)
        c_opt = self.weights.alpha * junior_rollout.option_value
        c_mut = self.weights.beta * mutation_report.kill_rate
        c_han = self.weights.gamma * handoff_report.error_rate
        total = max(0.0, c_opt + c_mut - c_han)

        return DOVRScore(
            task_id=task.task_id,
            candidate_id=candidate.candidate_id,
            label=candidate.label,
            t0_passed=True,
            t0_duration_sec=t0_res.duration_sec,
            junior_rollout=junior_rollout,
            mutation_report=mutation_report,
            handoff_report=handoff_report,
            total_reward=total,
            components={
                "option_value": c_opt,
                "mutation_kill": c_mut,
                "handoff_penalty": -c_han,
            },
        )

    def rank_candidates(
        self, task: TaskPair, candidates: list[CandidatePatch]
    ) -> list[tuple[CandidatePatch, DOVRScore]]:
        """Score and rank all candidates for Best-of-N selection (highest reward first)."""
        scored = [(cand, self.score_candidate(task, cand)) for cand in candidates]
        scored.sort(key=lambda pair: pair[1].total_reward, reverse=True)
        return scored

    def export_dpo_pairs(
        self,
        task: TaskPair,
        ranked: list[tuple[CandidatePatch, DOVRScore]],
        min_margin: float = 0.08,
    ) -> list[dict[str, Any]]:
        """Generate DPO/GRPO preference pairs where BOTH chosen and rejected passed T0!

        This is the key training signal missing from binary RLVR: contrasting two
        passing implementations where one leaves the codebase far more maintainable.
        """
        passing = [(cand, sc) for cand, sc in ranked if sc.t0_passed]
        pairs: list[dict[str, Any]] = []
        for i in range(len(passing)):
            for j in range(i + 1, len(passing)):
                c_win, s_win = passing[i]
                c_lose, s_lose = passing[j]
                margin = s_win.total_reward - s_lose.total_reward
                if margin >= min_margin:
                    pairs.append(
                        {
                            "task_id": task.task_id,
                            "prompt": task.t0_prompt,
                            "chosen_id": c_win.candidate_id,
                            "chosen_label": c_win.label,
                            "chosen_files": c_win.files,
                            "chosen_reward": round(s_win.total_reward, 4),
                            "rejected_id": c_lose.candidate_id,
                            "rejected_label": c_lose.label,
                            "rejected_files": c_lose.files,
                            "rejected_reward": round(s_lose.total_reward, 4),
                            "reward_margin": round(margin, 4),
                            "both_passed_t0": True,
                            "backend": self.backend.name,
                            "strip_comments_ablation": self.junior_config.strip_comments,
                        }
                    )
        return pairs


def save_dpo_jsonl(pairs: list[dict[str, Any]], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        for pair in pairs:
            fh.write(json.dumps(pair) + "\n")
