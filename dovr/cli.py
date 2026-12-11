"""Command-line interface for running DOVR smoke tests, ablations, and DPO export."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from benchmarks.smoke_tasks import get_smoke_suite
from dovr.engine import DOVREngine, save_dpo_jsonl
from dovr.evaluator import format_markdown_table, run_comparative_eval, save_eval_report
from dovr.junior import JuniorConfig
from dovr.miner import DEFAULT_BENCHMARK_REPOS, mine_commit_chains, mine_repo_suite, save_mined_chains_jsonl


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="dovr",
        description="Downstream Option-Value Rewards (DOVR) — verifiable maintainability reward engine.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    smoke = sub.add_parser("smoke-test", help="Run the built-in T0->T1 maintainability smoke test.")
    smoke.add_argument(
        "--backend",
        default="heuristic",
        help="Junior backend: 'heuristic', 'ollama:<model>', 'openai:<model>', 'gemini:<model>', 'anthropic:<model>'",
    )
    smoke.add_argument(
        "--strip-comments",
        action="store_true",
        help="Run comment-stripping ablation (proves signal is structural, not comment-hacking).",
    )
    smoke.add_argument(
        "--export-dpo",
        type=Path,
        default=None,
        help="Optional path to write JSONL DPO preference pairs (where both patches pass T0).",
    )
    smoke.add_argument(
        "--json",
        dest="as_json",
        action="store_true",
        help="Emit machine-readable JSON output.",
    )

    mine = sub.add_parser(
        "mine",
        help="Mine real (C0 -> C1 -> C2) sequential commit chains from a local Git repo or GitHub URL.",
    )
    mine.add_argument("repo", help="Local Git repository path or remote GitHub URL.")
    mine.add_argument(
        "--max-commits",
        type=int,
        default=100,
        help="Maximum recent first-parent commits to scan (default: 100).",
    )
    mine.add_argument(
        "--max-chains",
        type=int,
        default=10,
        help="Maximum commit chains to extract (default: 10).",
    )
    mine.add_argument(
        "--verify",
        action="store_true",
        help="Run pytest in isolated sandboxes on C1 and C2 to keep only verified passing chains.",
    )
    mine.add_argument(
        "--output",
        type=Path,
        default=Path("data/mined_chains.jsonl"),
        help="Output JSONL path (default: data/mined_chains.jsonl).",
    )

    ev = sub.add_parser(
        "eval",
        help="Run head-to-head comparison: Binary RLVR vs LLM-as-a-Judge vs DOVR (+ comment-stripping ablation).",
    )
    ev.add_argument(
        "--backend",
        default="heuristic",
        help="Evaluator backend: 'heuristic', 'ollama:<model>', 'openai:<model>', 'gemini:<model>', 'anthropic:<model>'",
    )
    ev.add_argument(
        "--no-ablation",
        action="store_true",
        help="Skip the comment-stripping ablation row for faster runs.",
    )
    ev.add_argument(
        "--output-json",
        type=Path,
        default=Path("reports/eval_report.json"),
        help="Path to write JSON evaluation report.",
    )
    ev.add_argument(
        "--output-md",
        type=Path,
        default=Path("reports/table1.md"),
        help="Path to write publication-ready Markdown Table 1.",
    )

    ms = sub.add_parser(
        "mine-suite",
        help="Scale the SWE-Horizon dataset across multiple pure-Python GitHub repositories.",
    )
    ms.add_argument(
        "--repos",
        nargs="*",
        default=None,
        help="Optional list of repo URLs/paths (defaults to curated 5-repo Python suite).",
    )
    ms.add_argument(
        "--max-commits",
        type=int,
        default=200,
        help="Max recent first-parent commits per repo (default: 200).",
    )
    ms.add_argument(
        "--max-chains-per-repo",
        type=int,
        default=12,
        help="Max chains to extract per repo (default: 12).",
    )
    ms.add_argument(
        "--verify",
        action="store_true",
        help="Verify each chain with pytest in isolated sandboxes.",
    )
    ms.add_argument(
        "--output",
        type=Path,
        default=Path("data/swe_horizon_v0.1.jsonl"),
        help="Output JSONL dataset path.",
    )
    ms.add_argument(
        "--manifest",
        type=Path,
        default=Path("data/swe_horizon_manifest.json"),
        help="Output JSON manifest path.",
    )

    args = parser.parse_args(argv)

    if args.command == "smoke-test":
        return _run_smoke_test(args)
    if args.command == "mine":
        return _run_mine(args)
    if args.command == "mine-suite":
        return _run_mine_suite(args)
    if args.command == "eval":
        return _run_eval(args)
    return 1


def _run_mine_suite(args: argparse.Namespace) -> int:
    repos = args.repos if args.repos else DEFAULT_BENCHMARK_REPOS
    chains, stats = mine_repo_suite(
        repos=repos,
        max_commits_per_repo=args.max_commits,
        max_chains_per_repo=args.max_chains_per_repo,
        verify=args.verify,
    )
    save_mined_chains_jsonl(chains, args.output)
    manifest = {
        "dataset": args.output.name,
        "total_chains": len(chains),
        "verified": args.verify,
        "repos": stats,
    }
    args.manifest.parent.mkdir(parents=True, exist_ok=True)
    args.manifest.write_text(json.dumps(manifest, indent=2), encoding="utf-8")

    print(f"\n=== SWE-Horizon Multi-Repo Dataset Build | total_chains={len(chains)} ===")
    for row in stats:
        print(f"  {row['repo']:<56} chains={row['chains_extracted']:<4} ({row['status']})")
    print(f"\nSaved dataset:  {args.output}")
    print(f"Saved manifest: {args.manifest}\n")
    return 0


def _run_eval(args: argparse.Namespace) -> int:
    suite = get_smoke_suite()
    report = run_comparative_eval(
        suite=suite,
        backend_spec=args.backend,
        include_ablation=not args.no_ablation,
    )
    save_eval_report(report, json_path=args.output_json, md_path=args.output_md)
    print("\n" + format_markdown_table(report) + "\n")
    print(f"Saved JSON report: {args.output_json}")
    print(f"Saved Markdown table: {args.output_md}")
    return 0


def _run_mine(args: argparse.Namespace) -> int:
    chains = mine_commit_chains(
        repo_source=args.repo,
        max_commits=args.max_commits,
        max_chains=args.max_chains,
        verify=args.verify,
    )
    save_mined_chains_jsonl(chains, args.output)
    print(f"\n=== DOVR Commit-Chain Miner | repo={args.repo} | verified={args.verify} ===")
    print(f"Found {len(chains)} valid (C0 -> C1 -> C2) chains:")
    for ch in chains:
        print(
            f"  - {ch.task.task_id}: overlap={ch.overlap_files} "
            f"(T0={ch.verified_t0}, T1={ch.verified_t1})"
        )
    print(f"Saved JSONL dataset to: {args.output}\n")
    return 0


def _run_smoke_test(args: argparse.Namespace) -> int:
    engine = DOVREngine(
        backend=args.backend,
        junior_config=JuniorConfig(strip_comments=args.strip_comments),
    )

    suite = get_smoke_suite()
    all_results: list[dict] = []
    all_dpo_pairs: list[dict] = []
    clean_wins = 0

    for task, candidates in suite:
        ranked = engine.rank_candidates(task, candidates)
        dpo_pairs = engine.export_dpo_pairs(task, ranked)
        all_dpo_pairs.extend(dpo_pairs)

        top_cand, top_score = ranked[0]
        if top_cand.label == "clean":
            clean_wins += 1

        all_results.append(
            {
                "task_id": task.task_id,
                "title": task.title,
                "winner": top_cand.label,
                "scores": [sc.to_dict() for _, sc in ranked],
                "dpo_pairs_generated": len(dpo_pairs),
            }
        )

    if args.export_dpo:
        save_dpo_jsonl(all_dpo_pairs, args.export_dpo)

    if args.as_json:
        print(json.dumps({"backend": engine.backend.name, "results": all_results}, indent=2))
        return 0

    # Pretty terminal report
    print(f"\n=== DOVR Smoke Test | backend={engine.backend.name} | strip_comments={args.strip_comments} ===\n")
    for item in all_results:
        print(f"Task: {item['task_id']} — {item['title']}")
        print(f"  {'Candidate':<16} {'T0':<5} {'T1(Jr)':<7} {'Turns':<6} {'Diff':<6} {'M_kill':<8} {'H_err':<7} {'DOVR':<7}")
        print(f"  {'-'*66}")
        for sc in item["scores"]:
            jr = sc["junior"] or {}
            mut = sc["mutation"] or {}
            han = sc["handoff"] or {}
            t0_str = "PASS" if sc["t0_passed"] else "FAIL"
            t1_str = "PASS" if jr.get("passed") else "FAIL"
            turns = str(jr.get("turns_used", "-"))
            diff = str(jr.get("diff_lines", "-"))
            mkill = f"{mut.get('kill_rate', 0.0):.2f}"
            herr = f"{han.get('error_rate', 0.0):.2f}"
            tot = f"{sc['total_reward']:.3f}"
            print(f"  {sc['label']:<16} {t0_str:<5} {t1_str:<7} {turns:<6} {diff:<6} {mkill:<8} {herr:<7} {tot:<7}")
        print(f"  Winner: {item['winner']} | DPO pairs extracted (both passed T0): {item['dpo_pairs_generated']}\n")

    print(f"Summary: Clean architecture ranked #1 on {clean_wins}/{len(suite)} tasks | Total DPO pairs: {len(all_dpo_pairs)}")
    if args.export_dpo:
        print(f"Exported DPO dataset to: {args.export_dpo}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
