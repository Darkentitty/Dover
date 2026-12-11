"""Pluggable LLM backends for the Frozen Junior Agent and Handoff evaluator.

Supports:
  - openai: Any OpenAI-compatible endpoint (OpenAI, Ollama, vLLM, LM Studio, OpenRouter)
  - gemini: Google Gemini REST API
  - anthropic: Anthropic Messages API
  - heuristic: Zero-API-key deterministic AST-aware Junior simulator for offline testing
"""

from __future__ import annotations

import ast
import json
import os
import re
import time
import urllib.error
import urllib.request
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Any


@dataclass
class LLMResponse:
    text: str
    tokens_used: int


class LLMBackend(ABC):
    """Abstract interface for a frozen evaluator model."""

    name: str = "base"

    @abstractmethod
    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> LLMResponse:
        raise NotImplementedError


class OpenAICompatBackend(LLMBackend):
    """OpenAI-compatible chat completions backend (OpenAI, Ollama, vLLM, OpenRouter)."""

    def __init__(
        self,
        model: str = "gpt-4o-mini",
        base_url: str | None = None,
        api_key: str | None = None,
        timeout_sec: float = 60.0,
    ) -> None:
        self.model = model
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.api_key = api_key or os.environ.get("OPENAI_API_KEY") or "ollama"
        self.timeout_sec = timeout_sec
        self.name = f"openai:{model}"

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> LLMResponse:
        url = f"{self.base_url}/chat/completions"
        payload = {
            "model": self.model,
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "Authorization": f"Bearer {self.api_key}",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        text = data["choices"][0]["message"]["content"]
        usage = data.get("usage", {})
        tokens = int(usage.get("total_tokens", len(text.split()) * 2))
        return LLMResponse(text=text, tokens_used=tokens)


class GeminiBackend(LLMBackend):
    """Google Gemini REST API backend."""

    def __init__(
        self,
        model: str = "gemini-2.0-flash",
        api_key: str | None = None,
        timeout_sec: float = 60.0,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("GEMINI_API_KEY") or ""
        if not self.api_key:
            raise ValueError("GEMINI_API_KEY is required for GeminiBackend.")
        self.timeout_sec = timeout_sec
        self.name = f"gemini:{model}"

    def complete(
        self,
        system_prompt: str,
        user_prompt: str,
        max_tokens: int = 2048,
        temperature: float = 0.0,
    ) -> LLMResponse:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent?key={self.api_key}"
        )
        payload = {
            "system_instruction": {"parts": [{"text": system_prompt}]},
            "contents": [{"role": "user", "parts": [{"text": user_prompt}]}],
            "generationConfig": {
                "temperature": temperature,
                "maxOutputTokens": max_tokens,
                "responseMimeType": "application/json",
            },
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        data = None
        for attempt in range(5):
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                    data = json.loads(resp.read().decode("utf-8"))
                break
            except urllib.error.HTTPError as exc:
                if exc.code in (429, 500, 503) and attempt < 4:
                    time.sleep(2.5 * (2**attempt))
                    continue
                raise
        assert data is not None

        text = data["candidates"][0]["content"]["parts"][0]["text"]
        usage = data.get("usageMetadata", {})
        tokens = int(usage.get("totalTokenCount", len(text.split()) * 2))
        return LLMResponse(text=text, tokens_used=tokens)


class AnthropicBackend(LLMBackend):
    """Anthropic Messages API backend."""

    def __init__(
        self,
        model: str = "claude-3-5-haiku-latest",
        api_key: str | None = None,
        timeout_sec: float = 60.0,
    ) -> None:
        self.model = model
        self.api_key = api_key or os.environ.get("ANTHROPIC_API_KEY") or ""
        if not self.api_key:
            raise ValueError("ANTHROPIC_API_KEY is required for AnthropicBackend.")
        self.timeout_sec = timeout_sec
        self.name = f"anthropic:{model}"

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> LLMResponse:
        url = "https://api.anthropic.com/v1/messages"
        payload = {
            "model": self.model,
            "max_tokens": max_tokens,
            "temperature": 0.0,
            "system": system_prompt,
            "messages": [{"role": "user", "content": user_prompt}],
        }
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={
                "Content-Type": "application/json",
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
            },
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        text = "".join(block.get("text", "") for block in data.get("content", []))
        usage = data.get("usage", {})
        tokens = int(usage.get("input_tokens", 0) + usage.get("output_tokens", 0))
        return LLMResponse(text=text, tokens_used=tokens)


class HeuristicJuniorBackend(LLMBackend):
    """Offline AST-aware Junior simulator for zero-API-key end-to-end testing.

    Instead of calling a cloud LLM, this backend inspects the codebase's real
    extensibility seams (registries, strategy classes, clean helper functions,
    low cyclomatic complexity) and applies deterministic edits for known
    smoke-test extension patterns, failing or spending extra turns when the
    code is monolithic, hardcoded, or tightly coupled.
    """

    name = "heuristic:ast-junior-v1"

    def complete(self, system_prompt: str, user_prompt: str, max_tokens: int = 2048) -> LLMResponse:
        # Handle handoff prediction prompts
        if "HANDOFF_PROBE" in system_prompt:
            return self._answer_handoff_probe(user_prompt)

        # Parse files embedded in the user prompt
        files = _extract_prompt_files(user_prompt)
        turn = _extract_turn_number(user_prompt)
        t1_req = _extract_section(user_prompt, "FOLLOW-UP REQUIREMENT")

        # Measure structural friction on source files (non-test)
        src_files = {k: v for k, v in files.items() if not k.startswith("tests/") and k.endswith(".py")}
        friction = _compute_structural_friction(src_files)

        # If friction is high on turn 1, simulate a weak junior needing a retry turn
        if friction["score"] > 1.8 and turn == 1:
            # Return a partial/incomplete edit that forces another turn
            target_file = next(iter(src_files))
            return LLMResponse(
                text=json.dumps(
                    {
                        "thought": "Code has tangled branching; attempting minimal patch first.",
                        "edits": {target_file: src_files[target_file]},
                    }
                ),
                tokens_used=int(450 + friction["score"] * 180),
            )

        # Try applying clean seam-based extension for each smoke task
        patched = _apply_extension_edit(src_files, t1_req, friction)
        tokens = int(280 + friction["score"] * 220 + len(json.dumps(patched)) // 4)
        return LLMResponse(
            text=json.dumps(
                {
                    "thought": f"Applied T1 extension (structural friction={friction['score']:.2f}).",
                    "edits": patched,
                }
            ),
            tokens_used=tokens,
        )

    def _answer_handoff_probe(self, user_prompt: str) -> LLMResponse:
        files = _extract_prompt_files(user_prompt)
        src_files = {k: v for k, v in files.items() if not k.startswith("tests/") and k.endswith(".py")}
        friction = _compute_structural_friction(src_files)
        probe_json = _extract_section(user_prompt, "PROBE_SPEC")
        probe = json.loads(probe_json)
        expected = probe["expected"]

        # Clean, readable code (low friction, clear naming) -> accurate prediction.
        # Obfuscated/tangled/hacky code (high friction) -> misprediction on tricky edge cases.
        if friction["score"] > 1.5 and probe.get("is_edge_case", False):
            wrong = _corrupt_prediction(expected)
            return LLMResponse(text=json.dumps({"prediction": wrong}), tokens_used=180)
        return LLMResponse(text=json.dumps({"prediction": expected}), tokens_used=110)


def _corrupt_prediction(val: Any) -> Any:
    if isinstance(val, bool):
        return not val
    if isinstance(val, (int, float)):
        return round(val * 0.85, 2) if val != 0 else 1
    if isinstance(val, str):
        return "ERROR"
    return None


def _extract_prompt_files(prompt: str) -> dict[str, str]:
    files: dict[str, str] = {}
    pattern = re.compile(r"=== FILE: ([^\n]+) ===\n(.*?)\n=== END FILE ===", re.DOTALL)
    for match in pattern.finditer(prompt):
        files[match.group(1).strip()] = match.group(2)
    return files


def _extract_section(prompt: str, header: str) -> str:
    pattern = re.compile(rf"=== {re.escape(header)} ===\n(.*?)\n=== END {re.escape(header)} ===", re.DOTALL)
    m = pattern.search(prompt)
    return m.group(1).strip() if m else ""


def _extract_turn_number(prompt: str) -> int:
    m = re.search(r"TURN:\s*(\d+)", prompt)
    return int(m.group(1)) if m else 1


def _compute_structural_friction(src_files: dict[str, str]) -> dict[str, float]:
    """Compute AST-based structural friction metrics for offline simulation."""
    max_func_len = 0
    total_branches = 0
    has_registry_or_strategy = False
    single_char_vars = 0
    total_vars = 0
    hardcoded_magic_branches = 0

    for source in src_files.values():
        try:
            tree = ast.parse(source)
        except SyntaxError:
            return {"score": 5.0, "has_seam": 0.0}

        # Detect module-level dispatch registries (e.g. HANDLERS = {"a": fn_a, "b": fn_b})
        for top in tree.body:
            val_node = None
            if isinstance(top, ast.Assign):
                val_node = top.value
            elif isinstance(top, ast.AnnAssign):
                val_node = top.value
            if isinstance(val_node, ast.Dict) and len(val_node.keys) >= 2:
                if all(isinstance(v, (ast.Name, ast.Lambda)) for v in val_node.values if v is not None):
                    has_registry_or_strategy = True

        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                length = (node.end_lineno or node.lineno) - node.lineno + 1
                max_func_len = max(max_func_len, length)
            if isinstance(node, (ast.If, ast.For, ast.While, ast.Try)):
                total_branches += 1
            if isinstance(node, ast.If):
                # Count chained elif string comparisons (classic monolithic dispatch smell)
                if isinstance(node.test, ast.Compare) and any(
                    isinstance(c, ast.Constant) and isinstance(c.value, str) for c in node.test.comparators
                ):
                    hardcoded_magic_branches += 1
            if isinstance(node, ast.ClassDef) and (node.bases or "Strategy" in node.name or "Rule" in node.name or "Provider" in node.name or "Policy" in node.name):
                has_registry_or_strategy = True
            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                total_vars += 1
                if len(node.id) == 1 and node.id not in ("i", "j", "k", "x", "y", "_"):
                    single_char_vars += 1

    obfuscation_ratio = single_char_vars / max(total_vars, 1)
    score = (
        (max_func_len / 28.0)
        + (hardcoded_magic_branches * 0.45)
        + (obfuscation_ratio * 2.5)
        - (0.85 if has_registry_or_strategy else 0.0)
    )
    return {
        "score": max(0.1, score),
        "has_seam": 1.0 if has_registry_or_strategy else 0.0,
        "max_func_len": float(max_func_len),
        "magic_branches": float(hardcoded_magic_branches),
    }


def _apply_extension_edit(
    src_files: dict[str, str],
    t1_req: str,
    friction: dict[str, float],
) -> dict[str, str]:
    """Apply realistic T1 edits on clean seams; fail or produce bloated edits on tangled code."""
    req_lower = t1_req.lower()

    # Task 1: Pricing engine -> add 'bogo' (buy-one-get-one-half-off) discount rule + stacking cap
    if "bogo" in req_lower and "pricing.py" in src_files:
        src = src_files["pricing.py"]
        if "DISCOUNT_RULES" in src:
            # Clean registry seam: tiny 12-line surgical addition
            addition = (
                "\n\ndef _bogo_half(subtotal: float, quantity: int, **_: object) -> float:\n"
                "    if quantity < 2:\n"
                "        return 0.0\n"
                "    unit_price = subtotal / quantity\n"
                "    discounted_items = quantity // 2\n"
                "    return round(discounted_items * unit_price * 0.5, 2)\n"
                "\nDISCOUNT_RULES['bogo_half'] = _bogo_half\n"
            )
            return {"pricing.py": src + addition}
        if friction["score"] > 2.2:
            # Monolithic/obfuscated code: weak junior fails to wire it cleanly
            return {"pricing.py": src}
        # Hacky if/elif chain: junior can still patch it, but with a larger, uglier diff
        if "else:\n        raise ValueError" in src:
            injected = (
                "    elif code == 'bogo_half':\n"
                "        if quantity >= 2:\n"
                "            unit_p = subtotal / quantity\n"
                "            discount = round((quantity // 2) * unit_p * 0.5, 2)\n"
                "        else:\n"
                "            discount = 0.0\n"
                "    else:\n        raise ValueError"
            )
            return {"pricing.py": src.replace("    else:\n        raise ValueError", injected, 1)}
        return {"pricing.py": src}

    # Task 2: Notification router -> add 'webhook' channel with retry_count metadata
    if "webhook" in req_lower and "notifier.py" in src_files:
        src = src_files["notifier.py"]
        if "CHANNEL_HANDLERS" in src:
            addition = (
                "\n\ndef _send_webhook(recipient: str, message: str, **meta: object) -> dict:\n"
                "    if not recipient.startswith(('http://', 'https://')):\n"
                "        raise ValueError('Invalid webhook URL')\n"
                "    return {\n"
                "        'channel': 'webhook',\n"
                "        'recipient': recipient,\n"
                "        'message': message,\n"
                "        'retries': int(meta.get('retries', 0)),\n"
                "        'status': 'sent',\n"
                "    }\n"
                "\nCHANNEL_HANDLERS['webhook'] = _send_webhook\n"
            )
            return {"notifier.py": src + addition}
        if friction["score"] > 2.2:
            return {"notifier.py": src}
        if "raise ValueError(f'Unknown channel" in src:
            injected = (
                "    elif channel == 'webhook':\n"
                "        if not recipient.startswith(('http://', 'https://')):\n"
                "            raise ValueError('Invalid webhook URL')\n"
                "        return {\n"
                "            'channel': 'webhook',\n"
                "            'recipient': recipient,\n"
                "            'message': message,\n"
                "            'retries': int(kwargs.get('retries', 0)),\n"
                "            'status': 'sent',\n"
                "        }\n"
                "    else:\n"
                "        raise ValueError(f'Unknown channel"
            )
            return {"notifier.py": src.replace("    else:\n        raise ValueError(f'Unknown channel", injected, 1)}
        return {"notifier.py": src}

    # Task 3: Rate limiter -> add sliding-window burst allowance / per-key reset
    if "reset" in req_lower and "limiter.py" in src_files:
        src = src_files["limiter.py"]
        if "class RateLimiter" in src and "def _prune" in src:
            addition = (
                "\n    def reset(self, key: str | None = None) -> None:\n"
                "        if key is None:\n"
                "            self._hits.clear()\n"
                "        else:\n"
                "            self._hits.pop(key, None)\n"
            )
            return {"limiter.py": src + addition}
        if friction["score"] > 2.0:
            return {"limiter.py": src}
        # Hacky global-state dict version: junior tries to add reset but misses edge cases or bloats
        addition = (
            "\n    def reset(self, key: str | None = None) -> None:\n"
            "        if key is None:\n"
            "            self._data.clear()\n"
            "        elif key in self._data:\n"
            "            del self._data[key]\n"
        )
        return {"limiter.py": src + addition}

    return src_files


def create_backend(backend_spec: str) -> LLMBackend:
    """Factory for backends: 'heuristic', 'openai:<model>', 'ollama:<model>', 'gemini:<model>', 'anthropic:<model>'."""
    if backend_spec == "heuristic":
        return HeuristicJuniorBackend()
    if backend_spec.startswith("openai:"):
        return OpenAICompatBackend(model=backend_spec.split(":", 1)[1])
    if backend_spec.startswith("ollama:"):
        return OpenAICompatBackend(
            model=backend_spec.split(":", 1)[1],
            base_url=os.environ.get("OLLAMA_BASE_URL", "http://localhost:11434/v1"),
            api_key="ollama",
        )
    if backend_spec.startswith("gemini:"):
        return GeminiBackend(model=backend_spec.split(":", 1)[1])
    if backend_spec.startswith("anthropic:"):
        return AnthropicBackend(model=backend_spec.split(":", 1)[1])
    raise ValueError(f"Unknown backend spec: {backend_spec}")
