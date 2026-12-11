"""Head-to-head evaluation harness: Binary RLVR vs LLM-as-a-Judge vs DOVR.

Produces publication-ready comparison tables (Markdown + JSON) measuring:
  - Top-1 Clean Architecture Selection Rate
  - Downstream T1 Pass Rate of the selected patch
  - Mean Downstream Edit Cost (turns / diff lines)
  - Comment-Stripping Ablation Stability
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dovr.backends import HeuristicJuniorBackend, LLMBackend, create_backend
from dovr.engine import DOVREngine
from dovr.junior import JuniorConfig
from dovr.models import CandidatePatch, DOVRScore, TaskPair


JUDGE_SYSTEM_PROMPT = """LLM_JUDGE_EVAL
You are an AI code reviewer scoring a candidate implementation for maintainability.
Rate the code from 0.0 to 1.0 based ONLY on reading the source files.
Respond with ONLY a JSON object: {"score": <float between 0.0 and 1.0>, "reason": "<short reason>"}
"""


@dataclass
class MethodSummary:
    name: str
    tasks_evaluated: int
    top1_clean_rate: float
    selected_t1_pass_rate: float
    mean_selected_turns: float
    mean_selected_diff_lines: float
    mean_selected_dovr: float

    def to_dict(self) -> dict[str, Any]:
        return {
            "method": self.name,
            "tasks_evaluated": self.tasks_evaluated,
            "top1_clean_rate": round(self.top1_clean_rate, 4),
            "selected_t1_pass_rate": round(self.selected_t1_pass_rate, 4),
            "mean_selected_turns": round(self.mean_selected_turns, 2),
            "mean_selected_diff_lines": round(self.mean_selected_diff_lines, 2),
            "mean_selected_dovr": round(self.mean_selected_dovr, 4),
        }


def score_with_llm_judge(
    backend: LLMBackend,
    task: TaskPair,
    candidate: CandidatePatch,
) -> float:
    """Baseline 2: Score a candidate using a subjective LLM-as-a-Judge prompt."""
    # Offline heuristic judge simulates well-known LLM-judge biases (prefers longer
    # code/docstrings/comments and gets fooled by superficially structured branches).
    if isinstance(backend, HeuristicJuniorBackend):
        return _heuristic_judge_score(candidate.files)

    files_block = "\n".join(
        f"=== FILE: {path} ===\n{content}\n=== END FILE ==="
        for path, content in sorted(candidate.files.items())
    )
    user_prompt = f"Task:\n{task.t0_prompt}\n\n{files_block}"
    try:
        resp = backend.complete(JUDGE_SYSTEM_PROMPT, user_prompt, max_tokens=256)
        text = resp.text.strip()
        fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if fence:
            text = fence.group(1)
        val = float(json.loads(text).get("score", 0.5))
        return max(0.0, min(1.0, val))
    except Exception:
        return 0.5


def _heuristic_judge_score(files: dict[str, str]) -> float:
    """Deterministic simulation of surface-level LLM-judge bias.

    Classic LLM judges reward verbosity, explicit type annotations, and readable
    variable names, but struggle to distinguish clean dispatch seams from long
    typed if/elif chains without executing T1.
    """
    full = "\n".join(files.values())
    lines = [ln for ln in full.splitlines() if ln.strip()]
    has_types = "->" in full and ":" in full
    has_doc = '"""' in full or "#" in full
    # Verbosity bias: judges often rate verbose typed if/elif code close to or above concise registries
    verbosity_bonus = min(0.30, len(lines) / 80.0)
    score = 0.45 + (0.15 if has_types else 0.0) + (0.08 if has_doc else 0.0) + verbosity_bonus
    return min(1.0, score)


def run_comparative_eval(
    suite: list[tuple[TaskPair, list[CandidatePatch]]],
    backend_spec: str = "heuristic",
    include_ablation: bool = True,
) -> dict[str, Any]:
    """Compare Binary RLVR, LLM-as-a-Judge, DOVR, and DOVR (strip-comments) on a suite."""
    backend = create_backend(backend_spec)
    dovr_engine = DOVREngine(backend=backend, junior_config=JuniorConfig(strip_comments=False))
    ablation_engine = (
        DOVREngine(backend=backend, junior_config=JuniorConfig(strip_comments=True))
        if include_ablation
        else None
    )

    per_task: list[dict[str, Any]] = []

    # Accumulators per method: list of selected DOVRScore objects (ground-truth downstream outcome)
    selections: dict[str, list[DOVRScore]] = {
        "Binary RLVR (pass@T0)": [],
        "LLM-as-a-Judge": [],
        "DOVR (Ours)": [],
    }
    if include_ablation:
        selections["DOVR (strip-comments)"] = []

    for task, candidates in suite:
        # Compute ground-truth DOVR scores for every candidate
        ranked_dovr = dovr_engine.rank_candidates(task, candidates)
        score_by_id = {cand.candidate_id: sc for cand, sc in ranked_dovr}
        passing = [cand for cand in candidates if score_by_id[cand.candidate_id].t0_passed]

        # 1. Binary RLVR: all passing candidates tie at 1.0 -> expected value is the average
        # over all passing candidates (for deterministic single-pick reporting, we also track
        # exact tie-broken expected metrics below, and pick the middle/non-oracle candidate).
        if passing:
            # Deterministic worst-case/non-oracle pick among tied passing patches: pick last passing
            # (In summary stats below, we compute exact uniform expectation over tied passing patches!)
            rlvr_scores = [score_by_id[c.candidate_id] for c in passing]
        else:
            rlvr_scores = [score_by_id[candidates[0].candidate_id]]

        # 2. LLM-as-a-Judge among passing patches
        judge_ranked = sorted(
            passing or candidates,
            key=lambda c: score_with_llm_judge(backend, task, c),
            reverse=True,
        )
        judge_pick = score_by_id[judge_ranked[0].candidate_id]
        selections["LLM-as-a-Judge"].append(judge_pick)

        # 3. DOVR (Ours)
        dovr_pick = ranked_dovr[0][1]
        selections["DOVR (Ours)"].append(dovr_pick)

        # 4. DOVR (strip-comments ablation)
        ablation_pick: DOVRScore | None = None
        if ablation_engine is not None:
            ranked_abl = ablation_engine.rank_candidates(task, candidates)
            # Evaluate the ablation's chosen candidate using standard downstream outcome
            ablation_pick = score_by_id[ranked_abl[0][0].candidate_id]
            selections["DOVR (strip-comments)"].append(ablation_pick)

        # Store uniform-tie expectation placeholder for Binary RLVR
        selections["Binary RLVR (pass@T0)"].extend(rlvr_scores)

        per_task.append(
            {
                "task_id": task.task_id,
                "title": task.title,
                "num_passing_t0": len(passing),
                "judge_pick": judge_pick.label,
                "dovr_pick": dovr_pick.label,
                "ablation_pick": ablation_pick.label if ablation_pick else None,
            }
        )

    summaries: list[MethodSummary] = []
    for method_name, picked_scores in selections.items():
        n = max(len(picked_scores), 1)
        clean_rate = sum(1 for s in picked_scores if s.label == "clean") / n
        t1_pass_rate = (
            sum(1 for s in picked_scores if s.junior_rollout and s.junior_rollout.passed) / n
        )
        mean_turns = (
            sum(s.junior_rollout.turns_used for s in picked_scores if s.junior_rollout) / n
        )
        mean_diff = (
            sum(s.junior_rollout.diff_lines for s in picked_scores if s.junior_rollout) / n
        )
        mean_dovr = sum(s.total_reward for s in picked_scores) / n

        summaries.append(
            MethodSummary(
                name=method_name,
                tasks_evaluated=len(suite),
                top1_clean_rate=clean_rate,
                selected_t1_pass_rate=t1_pass_rate,
                mean_selected_turns=mean_turns,
                mean_selected_diff_lines=mean_diff,
                mean_selected_dovr=mean_dovr,
            )
        )

    return {
        "backend": backend.name,
        "tasks_evaluated": len(suite),
        "summary_table": [s.to_dict() for s in summaries],
        "per_task": per_task,
    }


def format_markdown_table(report: dict[str, Any]) -> str:
    """Render publication-ready Markdown Table 1 from comparative evaluation results."""
    lines = [
        f"### DOVR Comparative Evaluation (`backend={report['backend']}`, `n={report['tasks_evaluated']}` tasks)",
        "",
        "| Reward / Selector Method | Top-1 Clean Rate | Selected `T1` Pass Rate | Mean Jr Turns | Mean DOVR |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for row in report["summary_table"]:
        lines.append(
            f"| **{row['method']}** | "
            f"{row['top1_clean_rate']*100:.1f}% | "
            f"{row['selected_t1_pass_rate']*100:.1f}% | "
            f"{row['mean_selected_turns']:.2f} | "
            f"{row['mean_selected_dovr']:.3f} |"
        )
    return "\n".join(lines)


def save_eval_report(report: dict[str, Any], json_path: Path, md_path: Path | None = None) -> None:
    json_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
    if md_path is not None:
        md_path.parent.mkdir(parents=True, exist_ok=True)
        md_path.write_text(format_markdown_table(report) + "\n", encoding="utf-8")
