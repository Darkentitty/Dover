"""Frozen Junior Agent runner for measuring Downstream Option-Value on T1."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass

from dovr.backends import LLMBackend
from dovr.models import JuniorRollout
from dovr.sandbox import compute_diff_stats, create_sandbox, strip_python_comments


JUNIOR_SYSTEM_PROMPT = """You are a fast, strict-budget Junior Software Engineer.
You are given an existing codebase and a follow-up requirement (T1).
Make the smallest, cleanest edit needed to satisfy T1 without breaking existing tests.

Respond with ONLY a JSON object of the form:
{
  "thought": "brief reasoning",
  "edits": {
    "relative/path.py": "full updated file contents"
  }
}
"""


@dataclass
class JuniorConfig:
    max_turns: int = 3
    cost_lambda: float = 0.25
    strip_comments: bool = False  # Ablation flag: removes comments/docstrings before showing code to Junior
    test_timeout_sec: float = 15.0


def run_junior_rollout(
    backend: LLMBackend,
    workspace_files: dict[str, str],
    t1_prompt: str,
    t1_tests: dict[str, str],
    config: JuniorConfig | None = None,
) -> JuniorRollout:
    """Drop the frozen Junior Agent into a sandbox with P0 and measure T1 cost."""
    cfg = config or JuniorConfig()

    # Prepare initial files (optionally stripping comments/docstrings from source for ablation)
    initial_files = dict(workspace_files)
    visible_files = dict(workspace_files)
    if cfg.strip_comments:
        for path, content in list(visible_files.items()):
            if path.endswith(".py") and not path.startswith("tests/"):
                visible_files[path] = strip_python_comments(content)

    # Full sandbox includes both existing tests (T0) and new follow-up tests (T1)
    sandbox_files = dict(visible_files)
    sandbox_files.update(t1_tests)

    turns_used = 0
    tokens_used = 0
    last_error: str | None = None
    trace: list[str] = []
    passed = False

    with create_sandbox(sandbox_files) as sbx:
        current_src = {k: v for k, v in visible_files.items() if not k.startswith("tests/")}
        last_test_feedback = ""

        for turn in range(1, cfg.max_turns + 1):
            turns_used = turn
            user_prompt = _format_junior_prompt(
                turn=turn,
                max_turns=cfg.max_turns,
                t1_prompt=t1_prompt,
                files=current_src,
                feedback=last_test_feedback,
            )

            try:
                resp = backend.complete(JUNIOR_SYSTEM_PROMPT, user_prompt)
                tokens_used += resp.tokens_used
                edits = _parse_edits_json(resp.text)
            except Exception as exc:
                last_error = f"Turn {turn} backend/parse error: {exc}"
                trace.append(last_error)
                continue

            # Only allow edits to non-test source files (prevents junior from hacking tests)
            safe_edits = {
                k: v for k, v in edits.items() if not k.startswith("tests/") and k.endswith(".py")
            }
            if safe_edits:
                sbx.write_files(safe_edits)
                current_src.update(safe_edits)

            test_result = sbx.run_pytest(timeout_sec=cfg.test_timeout_sec)
            trace.append(
                f"Turn {turn}: passed={test_result.passed} "
                f"({test_result.passed_count} passed, {test_result.failed_count} failed)"
            )
            if test_result.passed:
                passed = True
                break

            last_test_feedback = (test_result.stdout + "\n" + test_result.stderr)[-1500:]

        # Compute diff size relative to the pre-T1 source files
        pre_src = {k: v for k, v in visible_files.items() if not k.startswith("tests/")}
        diff_lines, files_touched = compute_diff_stats(pre_src, current_src)

    # Normalized cost combines turns, diff size, and token usage
    cost = (
        0.50 * (turns_used - 1)
        + 0.35 * (diff_lines / 25.0)
        + 0.15 * (tokens_used / 1000.0)
    )
    option_value = (1.0 / (1.0 + cfg.cost_lambda * cost)) if passed else 0.0

    return JuniorRollout(
        passed=passed,
        turns_used=turns_used,
        tokens_used=tokens_used,
        diff_lines=diff_lines,
        files_touched=files_touched,
        cost=cost,
        option_value=option_value,
        backend_name=backend.name,
        strip_comments_ablation=cfg.strip_comments,
        error=last_error,
        trace=trace,
    )


def _format_junior_prompt(
    turn: int,
    max_turns: int,
    t1_prompt: str,
    files: dict[str, str],
    feedback: str,
) -> str:
    parts = [f"TURN: {turn}/{max_turns}\n"]
    parts.append(f"=== FOLLOW-UP REQUIREMENT ===\n{t1_prompt}\n=== END FOLLOW-UP REQUIREMENT ===\n")
    for path, content in sorted(files.items()):
        parts.append(f"=== FILE: {path} ===\n{content}\n=== END FILE ===\n")
    if feedback:
        parts.append(f"=== PREVIOUS TEST FAILURE ===\n{feedback}\n=== END PREVIOUS TEST FAILURE ===\n")
    return "\n".join(parts)


def _parse_edits_json(raw_text: str) -> dict[str, str]:
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    data = json.loads(text)
    edits = data.get("edits", {})
    if not isinstance(edits, dict):
        raise ValueError("JSON 'edits' must be a dict mapping filepath -> content")
    return {str(k): str(v) for k, v in edits.items()}
