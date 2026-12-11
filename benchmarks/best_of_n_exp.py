"""Zero-Leakage Organic Best-of-N Code Generation Experiment.

Proves DOVR works on 100% organic, LLM-generated code (zero hand-crafted pairs):
  1. Generator samples N=3 independent T0 implementations from scratch (temp=0.8)
     seeing ONLY T0 prompt + T0 tests (never T1/T2/T3).
  2. Filter to candidates passing T0 100% (Binary RLVR ties them all at 1.0).
  3. DOVR scores passing candidates using ONLY T1 + T2 option value.
  4. All three selectors (Binary RLVR, LLM-as-a-Judge, DOVR Best-of-N) are
     evaluated on the COMPLETELY HELD-OUT, UNSEEN T3 PR!
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any

from benchmarks.horizon_suite import get_horizon_domains
from dovr.backends import GeminiBackend, create_backend
from dovr.evaluator import score_with_llm_judge
from dovr.junior import JuniorConfig, run_junior_rollout
from dovr.models import CandidatePatch, TaskPair
from dovr.sandbox import create_sandbox


GEN_SYSTEM_PROMPT = """You are a Python software engineer.
Implement the requested module cleanly so all T0 tests pass.
Respond with ONLY a JSON object:
{
  "files": {
    "<filename>.py": "<full python file contents>"
  }
}
"""

STYLE_HINTS = [
    "Focus on a concise, direct implementation that passes the tests quickly.",
    "Focus on clean modularity, helper functions, and clear separation of state and logic.",
    "Focus on thorough docstrings, defensive checks, and explicit inline state tracking.",
]


def _generate_organic_candidates(
    backend: Any,
    target_filename: str,
    t0_prompt: str,
    t0_tests: dict[str, str],
    n_samples: int = 3,
) -> list[CandidatePatch]:
    tests_text = "\n\n".join(f"=== {k} ===\n{v}" for k, v in t0_tests.items())
    candidates: list[CandidatePatch] = []

    for i in range(n_samples):
        hint = STYLE_HINTS[i % len(STYLE_HINTS)]
        user_prompt = (
            f"Target file: {target_filename}\n"
            f"Requirement:\n{t0_prompt}\n\n"
            f"Style guidance: {hint}\n\n"
            f"T0 Unit Tests that MUST pass:\n{tests_text}\n"
        )
        try:
            if isinstance(backend, GeminiBackend):
                resp = backend.complete(GEN_SYSTEM_PROMPT, user_prompt, max_tokens=2048, temperature=0.8)
            else:
                resp = backend.complete(GEN_SYSTEM_PROMPT, user_prompt, max_tokens=2048)

            text = resp.text.strip()
            fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
            if fence:
                text = fence.group(1)
            data = json.loads(text)
            files = data.get("files", {})
            if not isinstance(files, dict) or not files:
                continue

            # Keep only non-test .py files
            clean_files = {str(k): str(v) for k, v in files.items() if str(k).endswith(".py") and not str(k).startswith("tests/")}
            if not clean_files:
                continue

            # Verify T0 pass
            with create_sandbox({**clean_files, **t0_tests}) as sbx:
                t0_res = sbx.run_pytest(timeout_sec=15)

            if t0_res.passed:
                candidates.append(
                    CandidatePatch(
                        candidate_id=f"gen_{i+1}",
                        label=f"organic_{i+1}",
                        files=clean_files,
                        metadata={"style_hint": hint},
                    )
                )
        except Exception as exc:
            print(f"  [warn] sample {i+1} generation/parse failed: {exc}", flush=True)

    return candidates


def run_best_of_n(
    backend_spec: str = "gemini:gemini-3.5-flash-lite",
    domain_ids: list[str] | None = None,
    n_samples: int = 3,
    output_json: Path = Path("reports/best_of_n_gemini.json"),
    output_md: Path = Path("reports/best_of_n_table.md"),
) -> dict[str, Any]:
    target_ids = set(
        domain_ids
        or [
            "01_order_engine",
            "02_scheduler",
            "06_ledger",
            "07_circuit_breaker",
            "09_event_bus",
        ]
    )
    domains = [d for d in get_horizon_domains(include_extra=True) if d.domain_id in target_ids]
    backend = create_backend(backend_spec)

    domain_reports: list[dict[str, Any]] = []

    rlvr_t3_pass_vals: list[float] = []
    rlvr_t3_opt_vals: list[float] = []
    judge_t3_pass_vals: list[float] = []
    judge_t3_opt_vals: list[float] = []
    dovr_t3_pass_vals: list[float] = []
    dovr_t3_opt_vals: list[float] = []

    for dom in domains:
        target_filename = next(iter(dom.clean.files.keys()))
        print(f"[Best-of-N] Generating {n_samples} organic candidates for {dom.domain_id} ({target_filename})...", flush=True)
        passing_cands = _generate_organic_candidates(
            backend=backend,
            target_filename=target_filename,
            t0_prompt=dom.t0_prompt,
            t0_tests=dom.t0_tests,
            n_samples=n_samples,
        )
        print(f"  -> {len(passing_cands)}/{n_samples} organic candidates PASSED T0", flush=True)
        if len(passing_cands) < 2:
            continue

        task_stub = TaskPair(
            task_id=dom.domain_id,
            title=dom.title,
            base_files={},
            t0_prompt=dom.t0_prompt,
            t0_tests=dom.t0_tests,
            t1_prompt=dom.steps[0][1],
            t1_tests=dom.steps[0][2],
        )

        # Selection steps = T1, T2; Held-out unseen test = T3!
        sel_steps = dom.steps[:2]
        unseen_name, unseen_prompt, unseen_tests = dom.steps[2]

        scored_cands: list[dict[str, Any]] = []
        for cand in passing_cands:
            ws = {**cand.files, **dom.t0_tests}
            judge_score = score_with_llm_judge(backend, task_stub, cand)

            # DOVR selection score on T1 + T2 ONLY
            sel_opts = []
            for _, p, t in sel_steps:
                r = run_junior_rollout(
                    backend=backend,
                    workspace_files=ws,
                    t1_prompt=p,
                    t1_tests=t,
                    config=JuniorConfig(max_turns=1, cost_lambda=0.25),
                )
                sel_opts.append(r.option_value)
            dovr_sel_score = sum(sel_opts) / len(sel_opts)

            # Held-out UNSEEN T3 evaluation!
            t3_rollout = run_junior_rollout(
                backend=backend,
                workspace_files=ws,
                t1_prompt=unseen_prompt,
                t1_tests=unseen_tests,
                config=JuniorConfig(max_turns=1, cost_lambda=0.25),
            )

            scored_cands.append(
                {
                    "candidate_id": cand.candidate_id,
                    "judge_score": round(judge_score, 4),
                    "dovr_sel_t1_t2": round(dovr_sel_score, 4),
                    "unseen_t3_passed": t3_rollout.passed,
                    "unseen_t3_option_value": round(t3_rollout.option_value, 4),
                    "unseen_t3_diff_lines": t3_rollout.diff_lines,
                }
            )

        # Compare selectors on UNSEEN T3
        rlvr_avg_pass = sum(1.0 if c["unseen_t3_passed"] else 0.0 for c in scored_cands) / len(scored_cands)
        rlvr_avg_opt = sum(c["unseen_t3_option_value"] for c in scored_cands) / len(scored_cands)

        judge_pick = max(scored_cands, key=lambda c: c["judge_score"])
        dovr_pick = max(scored_cands, key=lambda c: c["dovr_sel_t1_t2"])

        rlvr_t3_pass_vals.append(rlvr_avg_pass)
        rlvr_t3_opt_vals.append(rlvr_avg_opt)
        judge_t3_pass_vals.append(1.0 if judge_pick["unseen_t3_passed"] else 0.0)
        judge_t3_opt_vals.append(judge_pick["unseen_t3_option_value"])
        dovr_t3_pass_vals.append(1.0 if dovr_pick["unseen_t3_passed"] else 0.0)
        dovr_t3_opt_vals.append(dovr_pick["unseen_t3_option_value"])

        domain_reports.append(
            {
                "domain_id": dom.domain_id,
                "title": dom.title,
                "unseen_t3_step": unseen_name,
                "passing_organic_count": len(passing_cands),
                "candidates": scored_cands,
                "rlvr_expected_t3_opt": round(rlvr_avg_opt, 4),
                "judge_pick_id": judge_pick["candidate_id"],
                "judge_pick_t3_opt": judge_pick["unseen_t3_option_value"],
                "dovr_pick_id": dovr_pick["candidate_id"],
                "dovr_pick_t3_opt": dovr_pick["unseen_t3_option_value"],
            }
        )

    m = max(len(domain_reports), 1)
    summary = {
        "backend": backend.name,
        "domains_evaluated": len(domain_reports),
        "n_samples_per_domain": n_samples,
        "binary_rlvr_unseen_t3_pass_rate": round(sum(rlvr_t3_pass_vals) / m, 4),
        "binary_rlvr_unseen_t3_option_value": round(sum(rlvr_t3_opt_vals) / m, 4),
        "llm_judge_unseen_t3_pass_rate": round(sum(judge_t3_pass_vals) / m, 4),
        "llm_judge_unseen_t3_option_value": round(sum(judge_t3_opt_vals) / m, 4),
        "dovr_unseen_t3_pass_rate": round(sum(dovr_t3_pass_vals) / m, 4),
        "dovr_unseen_t3_option_value": round(sum(dovr_t3_opt_vals) / m, 4),
    }

    report = {"summary": summary, "domains": domain_reports}
    output_json.parent.mkdir(parents=True, exist_ok=True)
    output_json.write_text(json.dumps(report, indent=2), encoding="utf-8")

    md_lines = [
        f"### Organic Best-of-N Selection (Zero-Leakage Evaluation on Held-Out Unseen `T3`, `backend={backend.name}`)",
        "",
        "| Selector Method | Unseen `T3` Pass Rate | Mean Unseen `T3` Option Value |",
        "| :--- | :---: | :---: |",
        f"| **Binary RLVR (`pass@T0` avg)** | {summary['binary_rlvr_unseen_t3_pass_rate']*100:.1f}% | {summary['binary_rlvr_unseen_t3_option_value']:.4f} |",
        f"| **LLM-as-a-Judge** | {summary['llm_judge_unseen_t3_pass_rate']*100:.1f}% | {summary['llm_judge_unseen_t3_option_value']:.4f} |",
        f"| **DOVR Best-of-N (selected on `T1+T2`)** | **{summary['dovr_unseen_t3_pass_rate']*100:.1f}%** | **{summary['dovr_unseen_t3_option_value']:.4f}** |",
        "",
        "#### Per-Domain Breakdown (Unseen `T3` Option Value)",
        "| Domain | Organic `T0` Pass | Binary RLVR (avg) | LLM Judge Pick | **DOVR Pick** |",
        "| :--- | :---: | :---: | :---: | :---: |",
    ]
    for d in domain_reports:
        md_lines.append(
            f"| **{d['title']}** | {d['passing_organic_count']}/{n_samples} | "
            f"{d['rlvr_expected_t3_opt']:.3f} | "
            f"{d['judge_pick_t3_opt']:.3f} (`{d['judge_pick_id']}`) | "
            f"**{d['dovr_pick_t3_opt']:.3f}** (`{d['dovr_pick_id']}`) |"
        )
    md_text = "\n".join(md_lines)
    output_md.write_text(md_text + "\n", encoding="utf-8")
    print("\n" + md_text + "\n")
    return report


if __name__ == "__main__":
    spec = sys.argv[1] if len(sys.argv) > 1 else "gemini:gemini-3.5-flash-lite"
    run_best_of_n(spec)
