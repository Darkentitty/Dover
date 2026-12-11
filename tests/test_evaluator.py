"""Tests for the head-to-head comparative evaluator (Binary RLVR vs LLM-Judge vs DOVR)."""

from __future__ import annotations

from pathlib import Path

from benchmarks.smoke_tasks import get_smoke_suite
from dovr.evaluator import format_markdown_table, run_comparative_eval, save_eval_report


def test_comparative_eval_dovr_beats_binary_rlvr(tmp_path: Path):
    # Use first 2 tasks for fast test execution
    suite = get_smoke_suite()[:2]
    report = run_comparative_eval(suite, backend_spec="heuristic", include_ablation=True)

    rows = {r["method"]: r for r in report["summary_table"]}
    assert "Binary RLVR (pass@T0)" in rows
    assert "LLM-as-a-Judge" in rows
    assert "DOVR (Ours)" in rows
    assert "DOVR (strip-comments)" in rows

    # DOVR must achieve 100% clean selection & 100% T1 pass rate, beating BOTH Binary RLVR and LLM-as-a-Judge
    assert rows["DOVR (Ours)"]["top1_clean_rate"] == 1.0
    assert rows["DOVR (Ours)"]["selected_t1_pass_rate"] == 1.0
    assert rows["DOVR (Ours)"]["mean_selected_dovr"] > rows["Binary RLVR (pass@T0)"]["mean_selected_dovr"]
    assert rows["DOVR (Ours)"]["top1_clean_rate"] > rows["LLM-as-a-Judge"]["top1_clean_rate"]
    assert rows["DOVR (strip-comments)"]["top1_clean_rate"] == 1.0

    md = format_markdown_table(report)
    assert "| **DOVR (Ours)** |" in md

    json_out = tmp_path / "report.json"
    md_out = tmp_path / "table1.md"
    save_eval_report(report, json_out, md_out)
    assert json_out.is_file()
    assert md_out.is_file()
