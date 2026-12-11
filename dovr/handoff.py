"""Zero-Context Handoff evaluator (H_handoff).

Measures the epistemic load of a patch: a fresh evaluator model with NO chat
history sees only the source code and must predict outputs on boundary/edge-case
inputs. Self-documenting, predictable code yields low handoff error.
"""

from __future__ import annotations

import json
import re
from typing import Any

from dovr.backends import LLMBackend
from dovr.models import HandoffReport


HANDOFF_SYSTEM_PROMPT = """HANDOFF_PROBE
You are a fresh engineer reviewing unfamiliar code with zero prior context.
Given the source files and a specific input probe, predict the EXACT return value.
Respond with ONLY a JSON object: {"prediction": <value>}
"""


def evaluate_handoff(
    backend: LLMBackend,
    source_files: dict[str, str],
    probes: list[dict[str, Any]],
) -> HandoffReport:
    """Run zero-context behavioral prediction probes against source_files."""
    if not probes:
        return HandoffReport(total_probes=0, correct_predictions=0, error_rate=0.0, details=[])

    correct = 0
    details: list[dict[str, Any]] = []

    files_block = "\n".join(
        f"=== FILE: {path} ===\n{content}\n=== END FILE ==="
        for path, content in sorted(source_files.items())
        if path.endswith(".py") and not path.startswith("tests/")
    )

    for probe in probes:
        user_prompt = (
            f"{files_block}\n\n"
            f"=== PROBE_SPEC ===\n{json.dumps(probe)}\n=== END PROBE_SPEC ===\n"
            f"Question: {probe['question']}\n"
        )
        predicted = None
        is_correct = False
        try:
            resp = backend.complete(HANDOFF_SYSTEM_PROMPT, user_prompt, max_tokens=256)
            predicted = _parse_prediction(resp.text)
            is_correct = _values_match(predicted, probe["expected"])
        except Exception:
            is_correct = False

        if is_correct:
            correct += 1
        details.append(
            {
                "question": probe["question"],
                "expected": probe["expected"],
                "predicted": predicted,
                "correct": is_correct,
            }
        )

    total = len(probes)
    error_rate = 1.0 - (correct / total)
    return HandoffReport(
        total_probes=total,
        correct_predictions=correct,
        error_rate=error_rate,
        details=details,
    )


def _parse_prediction(raw_text: str) -> Any:
    text = raw_text.strip()
    fence = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    if fence:
        text = fence.group(1)
    data = json.loads(text)
    return data.get("prediction")


def _values_match(predicted: Any, expected: Any) -> bool:
    if isinstance(expected, float) and isinstance(predicted, (int, float)):
        return abs(float(predicted) - expected) < 1e-4
    return predicted == expected
