"""Isolated workspace sandbox and pytest execution utilities."""

from __future__ import annotations

import difflib
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import tokenize
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from dovr.models import TestRunResult


def strip_python_comments(source: str) -> str:
    """Remove comments and docstrings from Python source without breaking syntax.

    Used for the comment-stripping ablation: verifies that high DOVR scores come
    from clean code structure rather than prompt-injecting the frozen Junior Agent
    through comments or docstrings.
    """
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
    except tokenize.TokenError:
        return source

    cleaned: list[tokenize.TokenInfo] = []
    prev_type = tokenize.INDENT
    for tok in tokens:
        if tok.type == tokenize.COMMENT:
            continue
        # Strip standalone docstring expressions
        if tok.type == tokenize.STRING and prev_type in (
            tokenize.INDENT,
            tokenize.NEWLINE,
            tokenize.NL,
            tokenize.ENCODING,
        ):
            # Replace docstring with `pass` only if needed; safest is keeping empty string
            cleaned.append(tok._replace(string='""'))
            prev_type = tok.type
            continue
        cleaned.append(tok)
        if tok.type not in (tokenize.NL, tokenize.COMMENT):
            prev_type = tok.type

    try:
        return tokenize.untokenize(cleaned)
    except Exception:
        return source


def compute_diff_stats(before: dict[str, str], after: dict[str, str]) -> tuple[int, int]:
    """Return (changed_lines, files_touched) between two file maps."""
    all_keys = set(before) | set(after)
    changed_lines = 0
    files_touched = 0
    for key in sorted(all_keys):
        old_text = before.get(key, "")
        new_text = after.get(key, "")
        if old_text == new_text:
            continue
        files_touched += 1
        diff = difflib.unified_diff(
            old_text.splitlines(),
            new_text.splitlines(),
            lineterm="",
        )
        for line in diff:
            if line.startswith(("+++", "---", "@@")):
                continue
            if line.startswith(("+", "-")):
                changed_lines += 1
    return changed_lines, files_touched


class Sandbox:
    """Temporary directory sandbox for safely executing candidate patches and tests."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def write_files(self, files: dict[str, str]) -> None:
        for rel_path, content in files.items():
            target = (self.root / rel_path).resolve()
            if not str(target).startswith(str(self.root.resolve())):
                raise ValueError(f"Path escapes sandbox: {rel_path}")
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(content, encoding="utf-8")

    def read_files(self, rel_paths: list[str] | None = None) -> dict[str, str]:
        result: dict[str, str] = {}
        if rel_paths is not None:
            for rel in rel_paths:
                p = self.root / rel
                if p.is_file():
                    result[rel] = p.read_text(encoding="utf-8")
            return result
        for path in self.root.rglob("*.py"):
            if "__pycache__" in path.parts or ".pytest_cache" in path.parts:
                continue
            rel = path.relative_to(self.root).as_posix()
            result[rel] = path.read_text(encoding="utf-8")
        return result

    def run_pytest(self, test_targets: list[str] | None = None, timeout_sec: float = 20.0) -> TestRunResult:
        cmd = [sys.executable, "-m", "pytest", "-q", "--tb=short"]
        if test_targets:
            cmd.extend(test_targets)

        env = os.environ.copy()
        env["PYTHONPATH"] = str(self.root) + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
        env["PYTHONDONTWRITEBYTECODE"] = "1"

        start = time.perf_counter()
        try:
            proc = subprocess.run(
                cmd,
                cwd=self.root,
                env=env,
                capture_output=True,
                text=True,
                timeout=timeout_sec,
            )
            duration = time.perf_counter() - start
            stdout = proc.stdout
            stderr = proc.stderr
            rc = proc.returncode
        except subprocess.TimeoutExpired as exc:
            duration = time.perf_counter() - start
            stdout = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
            stderr = f"pytest timed out after {timeout_sec}s"
            rc = 124

        passed_count, failed_count = _parse_pytest_counts(stdout + "\n" + stderr)
        return TestRunResult(
            passed=(rc == 0 and passed_count > 0),
            returncode=rc,
            passed_count=passed_count,
            failed_count=failed_count,
            duration_sec=duration,
            stdout=stdout,
            stderr=stderr,
        )


def _parse_pytest_counts(output: str) -> tuple[int, int]:
    passed = 0
    failed = 0
    m_pass = re.search(r"(\d+)\s+passed", output)
    if m_pass:
        passed = int(m_pass.group(1))
    for pattern in (r"(\d+)\s+failed", r"(\d+)\s+error"):
        m_fail = re.search(pattern, output)
        if m_fail:
            failed += int(m_fail.group(1))
    return passed, failed


@contextmanager
def create_sandbox(files: dict[str, str]) -> Iterator[Sandbox]:
    """Context manager creating and cleaning up an isolated sandbox workspace."""
    tmp_dir = Path(tempfile.mkdtemp(prefix="dovr_sbx_"))
    try:
        sbx = Sandbox(tmp_dir)
        sbx.write_files(files)
        yield sbx
    finally:
        shutil.rmtree(tmp_dir, ignore_errors=True)
