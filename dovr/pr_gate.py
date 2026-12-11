"""DOVR CI/CD PR Gate — Real-World Developer Workflow Integration.

Given 2+ candidate Pull Requests that ALL pass current CI tests (T0), the
DOVR PR Gate simulates upcoming sprint requirements using a frozen Junior
Agent + AST mutation survival, then outputs an actionable GitHub/GitLab-style
MERGE / BLOCK verdict with exact future-change cost and failure traces.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dovr.backends import create_backend
from dovr.junior import JuniorConfig, run_junior_rollout
from dovr.models import CandidatePatch
from dovr.mutation import evaluate_mutation_survival
from dovr.sandbox import create_sandbox


@dataclass
class FutureSprintCheck:
    sprint_id: str
    title: str
    requirement: str
    tests: dict[str, str]


@dataclass
class PRCandidate:
    pr_id: str
    author: str
    summary: str
    patch: CandidatePatch


def run_pr_gate(
    pr_candidates: list[PRCandidate],
    t0_tests: dict[str, str],
    future_sprints: list[FutureSprintCheck],
    backend_spec: str = "gemini:gemini-3.5-flash-lite",
    max_mutants: int = 8,
) -> dict[str, Any]:
    """Run DOVR PR Gate across competing green PRs and produce a MERGE/BLOCK decision."""
    backend = create_backend(backend_spec)
    evaluated: list[dict[str, Any]] = []

    for pr in pr_candidates:
        ws = {**pr.patch.files, **t0_tests}
        with create_sandbox(ws) as sbx:
            t0_res = sbx.run_pytest(timeout_sec=15)

        if not t0_res.passed:
            evaluated.append(
                {
                    "pr_id": pr.pr_id,
                    "author": pr.author,
                    "summary": pr.summary,
                    "ci_t0_passed": False,
                    "mutation_kill_rate": 0.0,
                    "sprints": [],
                    "dovr_gate_score": 0.0,
                    "verdict": "BLOCK (Failed T0 CI)",
                }
            )
            continue

        mut_report = evaluate_mutation_survival(ws, max_mutants_per_file=max_mutants)

        sprint_results = []
        opt_sum = 0.0
        total_diff = 0
        passed_sprints = 0

        for sp in future_sprints:
            rollout = run_junior_rollout(
                backend=backend,
                workspace_files=ws,
                t1_prompt=sp.requirement,
                t1_tests=sp.tests,
                config=JuniorConfig(max_turns=1, cost_lambda=0.25),
            )
            sprint_results.append(
                {
                    "sprint_id": sp.sprint_id,
                    "title": sp.title,
                    "passed": rollout.passed,
                    "diff_lines": rollout.diff_lines,
                    "tokens": rollout.tokens_used,
                    "option_value": round(rollout.option_value, 4),
                    "trace": rollout.trace,
                }
            )
            if rollout.passed:
                passed_sprints += 1
                opt_sum += rollout.option_value
                total_diff += rollout.diff_lines

        mean_opt = opt_sum / max(len(future_sprints), 1)
        gate_score = round(0.75 * mean_opt + 0.25 * mut_report.kill_rate, 4)

        evaluated.append(
            {
                "pr_id": pr.pr_id,
                "author": pr.author,
                "summary": pr.summary,
                "ci_t0_passed": True,
                "t0_test_count": t0_res.passed_count,
                "mutation_kill_rate": round(mut_report.kill_rate, 4),
                "mutants_killed": mut_report.killed_mutants,
                "mutants_total": mut_report.total_mutants,
                "sprints_passed": passed_sprints,
                "sprints_total": len(future_sprints),
                "total_future_diff_lines": total_diff,
                "mean_option_value": round(mean_opt, 4),
                "dovr_gate_score": gate_score,
                "sprints": sprint_results,
            }
        )

    evaluated.sort(key=lambda r: r["dovr_gate_score"], reverse=True)
    for idx, row in enumerate(evaluated):
        if not row["ci_t0_passed"]:
            continue
        if idx == 0:
            row["verdict"] = "APPROVE & MERGE"
        else:
            gap = round(evaluated[0]["dovr_gate_score"] - row["dovr_gate_score"], 3)
            row["verdict"] = f"REQUEST CHANGES (-{gap:.3f} DOVR vs {evaluated[0]['pr_id']})"

    return {
        "backend": backend.name,
        "recommended_pr": evaluated[0]["pr_id"] if evaluated else None,
        "candidates": evaluated,
    }


def render_pr_gate_markdown(result: dict[str, Any]) -> str:
    """Format a GitHub/GitLab PR Gate bot review comment."""
    lines = [
        f"## DOVR Architectural PR Gate Report (`evaluator: {result['backend']}`)",
        "",
        f"**Recommended Merge:** `{result['recommended_pr']}`",
        "",
        "| Pull Request | CI (`T0`) | Future Sprints Passed | Total Future Diff | AST Mutation Kill | **DOVR Gate Score** | Verdict |",
        "| :--- | :---: | :---: | :---: | :---: | :---: | :--- |",
    ]
    for c in result["candidates"]:
        t0 = f"PASS ({c.get('t0_test_count', 0)} tests)" if c["ci_t0_passed"] else "FAIL"
        sp = f"{c.get('sprints_passed', 0)}/{c.get('sprints_total', 0)}"
        mut = f"{c['mutation_kill_rate']*100:.0f}% ({c.get('mutants_killed', 0)}/{c.get('mutants_total', 0)})"
        lines.append(
            f"| **`{c['pr_id']}`** ({c['author']}) | {t0} | **{sp}** | "
            f"{c.get('total_future_diff_lines', 0)} lines | {mut} | **{c['dovr_gate_score']:.3f}** | **{c['verdict']}** |"
        )

    lines.append("")
    lines.append("### Simulated Future Sprint Trace")
    for c in result["candidates"]:
        lines.append(f"\n#### `{c['pr_id']}` — {c['summary']}")
        for sp in c["sprints"]:
            status = "PASS" if sp["passed"] else "FAIL"
            lines.append(
                f"- **{sp['sprint_id']} ({sp['title']}):** `{status}` | "
                f"diff: `{sp['diff_lines']} lines` | tokens: `{sp['tokens']}` | option value: `{sp['option_value']:.3f}`"
            )
    return "\n".join(lines)


def save_pr_gate_report(result: dict[str, Any], md_path: Path, json_path: Path) -> None:
    md_path.parent.mkdir(parents=True, exist_ok=True)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    md_path.write_text(render_pr_gate_markdown(result) + "\n", encoding="utf-8")
    json_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
