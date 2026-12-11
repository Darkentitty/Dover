"""Git Commit-Chain Miner: extracts real (C0 -> C1 -> C2) T0->T1 tasks from Git repos.

Finds sequential commits where C1 modifies Python source files and C2 later
modifies overlapping source files + adds/updates tests. That overlap guarantees
C2 is a genuine follow-up evolution on top of C1's architecture.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from dovr.models import CandidatePatch, TaskPair
from dovr.sandbox import create_sandbox


@dataclass
class MinedChain:
    """A mined (C0 -> C1 -> C2) commit triple with its extracted TaskPair and gold P0."""

    repo_name: str
    c0_sha: str
    c1_sha: str
    c2_sha: str
    overlap_files: list[str]
    task: TaskPair
    gold_p0: CandidatePatch
    verified_t0: bool | None = None
    verified_t1: bool | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "repo_name": self.repo_name,
            "c0_sha": self.c0_sha,
            "c1_sha": self.c1_sha,
            "c2_sha": self.c2_sha,
            "overlap_files": self.overlap_files,
            "verified_t0": self.verified_t0,
            "verified_t1": self.verified_t1,
            "task": {
                "task_id": self.task.task_id,
                "title": self.task.title,
                "base_files": self.task.base_files,
                "t0_prompt": self.task.t0_prompt,
                "t0_tests": self.task.t0_tests,
                "t1_prompt": self.task.t1_prompt,
                "t1_tests": self.task.t1_tests,
            },
            "gold_p0": {
                "candidate_id": self.gold_p0.candidate_id,
                "label": self.gold_p0.label,
                "files": self.gold_p0.files,
            },
        }


def _git(repo_dir: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args],
        cwd=repo_dir,
        capture_output=True,
        text=True,
        check=True,
    )
    return proc.stdout


def _is_test_file(path: str) -> bool:
    p = path.replace("\\", "/")
    name = p.rsplit("/", 1)[-1]
    return p.endswith(".py") and (
        p.startswith("tests/")
        or "/tests/" in p
        or name.startswith("test_")
        or name.endswith("_test.py")
    )


def _is_source_py(path: str) -> bool:
    return path.endswith(".py") and not _is_test_file(path)


def _list_changed_files(repo_dir: Path, parent_sha: str, commit_sha: str) -> list[str]:
    out = _git(repo_dir, "diff", "--name-only", parent_sha, commit_sha)
    return [line.strip() for line in out.splitlines() if line.strip()]


def _read_tree_py_files(repo_dir: Path, sha: str, max_files: int = 200) -> dict[str, str]:
    """Read all Python files in the repo at a given commit SHA."""
    out = _git(repo_dir, "ls-tree", "-r", "--name-only", sha)
    py_paths = [p.strip() for p in out.splitlines() if p.strip().endswith(".py")][:max_files]
    files: dict[str, str] = {}
    for rel in py_paths:
        try:
            files[rel] = _git(repo_dir, "show", f"{sha}:{rel}")
        except subprocess.CalledProcessError:
            continue
    return files


def _commit_message(repo_dir: Path, sha: str) -> str:
    return _git(repo_dir, "show", "-s", "--format=%B", sha).strip()


def mine_commit_chains(
    repo_source: str | Path,
    max_commits: int = 100,
    max_chains: int = 10,
    verify: bool = False,
    test_timeout_sec: float = 20.0,
) -> list[MinedChain]:
    """Mine sequential (C0 -> C1 -> C2) commit chains from a local Git repo or remote URL."""
    source_str = str(repo_source)
    cloned_tmp: Path | None = None

    if source_str.startswith(("http://", "https://", "git@")):
        cloned_tmp = Path(tempfile.mkdtemp(prefix="dovr_clone_"))
        subprocess.run(
            ["git", "clone", "--depth", str(max_commits + 5), source_str, str(cloned_tmp)],
            check=True,
            capture_output=True,
            text=True,
        )
        repo_dir = cloned_tmp
        repo_name = source_str.rstrip("/").rsplit("/", 1)[-1].removesuffix(".git")
    else:
        repo_dir = Path(repo_source).resolve()
        repo_name = repo_dir.name

    try:
        return _mine_local_repo(
            repo_dir=repo_dir,
            repo_name=repo_name,
            max_commits=max_commits,
            max_chains=max_chains,
            verify=verify,
            test_timeout_sec=test_timeout_sec,
        )
    finally:
        if cloned_tmp is not None:
            shutil.rmtree(cloned_tmp, ignore_errors=True)


def _mine_local_repo(
    repo_dir: Path,
    repo_name: str,
    max_commits: int,
    max_chains: int,
    verify: bool,
    test_timeout_sec: float,
) -> list[MinedChain]:
    log_out = _git(repo_dir, "log", "--first-parent", f"-n{max_commits}", "--reverse", "--format=%H")
    shas = [line.strip() for line in log_out.splitlines() if line.strip()]
    if len(shas) < 3:
        return []

    chains: list[MinedChain] = []

    for i in range(len(shas) - 2):
        if len(chains) >= max_chains:
            break

        c0, c1, c2 = shas[i], shas[i + 1], shas[i + 2]
        c1_changed = _list_changed_files(repo_dir, c0, c1)
        c2_changed = _list_changed_files(repo_dir, c1, c2)

        c1_src = {f for f in c1_changed if _is_source_py(f)}
        c2_src = {f for f in c2_changed if _is_source_py(f)}
        c2_tests_changed = {f for f in c2_changed if _is_test_file(f)}

        overlap = sorted(c1_src & c2_src)
        if not overlap or not c2_tests_changed:
            continue

        c0_files = _read_tree_py_files(repo_dir, c0)
        c1_files = _read_tree_py_files(repo_dir, c1)
        c2_files = _read_tree_py_files(repo_dir, c2)

        c0_src_only = {k: v for k, v in c0_files.items() if not _is_test_file(k)}
        c1_src_only = {k: v for k, v in c1_files.items() if not _is_test_file(k)}
        c1_tests = {k: v for k, v in c1_files.items() if _is_test_file(k)}
        c2_tests = {k: v for k, v in c2_files.items() if _is_test_file(k)}

        if not c1_tests or not c2_tests:
            continue

        verified_t0: bool | None = None
        verified_t1: bool | None = None
        if verify:
            with create_sandbox({**c1_src_only, **c1_tests}) as sbx1:
                verified_t0 = sbx1.run_pytest(timeout_sec=test_timeout_sec).passed
            c2_src_only = {k: v for k, v in c2_files.items() if not _is_test_file(k)}
            with create_sandbox({**c2_src_only, **c2_tests}) as sbx2:
                verified_t1 = sbx2.run_pytest(timeout_sec=test_timeout_sec).passed
            if not (verified_t0 and verified_t1):
                continue

        c1_msg = _commit_message(repo_dir, c1)
        c2_msg = _commit_message(repo_dir, c2)
        task_id = f"{repo_name}_{c1[:7]}_{c2[:7]}"

        task = TaskPair(
            task_id=task_id,
            title=f"{repo_name}: {c1_msg.splitlines()[0][:60]} -> {c2_msg.splitlines()[0][:60]}",
            base_files=c0_src_only,
            t0_prompt=f"Implement the following change in {', '.join(sorted(c1_src))}:\n{c1_msg}",
            t0_tests=c1_tests,
            t1_prompt=f"Implement the follow-up change in {', '.join(overlap)}:\n{c2_msg}",
            t1_tests=c2_tests,
        )

        # Gold human P0 patch = only the source files added/modified in C1
        gold_patch_files = {k: c1_src_only[k] for k in c1_src if k in c1_src_only}
        gold_p0 = CandidatePatch(
            candidate_id=f"gold_{c1[:7]}",
            label="human_gold",
            files=gold_patch_files,
            metadata={"commit": c1},
        )

        chains.append(
            MinedChain(
                repo_name=repo_name,
                c0_sha=c0,
                c1_sha=c1,
                c2_sha=c2,
                overlap_files=overlap,
                task=task,
                gold_p0=gold_p0,
                verified_t0=verified_t0,
                verified_t1=verified_t1,
            )
        )

    return chains


def save_mined_chains_jsonl(chains: list[MinedChain], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", encoding="utf-8") as fh:
        for chain in chains:
            fh.write(json.dumps(chain.to_dict()) + "\n")


DEFAULT_BENCHMARK_REPOS: list[str] = [
    "https://github.com/more-itertools/more-itertools.git",
    "https://github.com/pallets/itsdangerous.git",
    "https://github.com/pallets/click.git",
    "https://github.com/pypa/packaging.git",
    "https://github.com/python-attrs/attrs.git",
]


def mine_repo_suite(
    repos: list[str] | None = None,
    max_commits_per_repo: int = 200,
    max_chains_per_repo: int = 12,
    verify: bool = False,
) -> tuple[list[MinedChain], list[dict[str, Any]]]:
    """Mine (C0 -> C1 -> C2) chains across multiple repositories, skipping any repo errors."""
    repo_list = repos or DEFAULT_BENCHMARK_REPOS
    all_chains: list[MinedChain] = []
    repo_stats: list[dict[str, Any]] = []

    for repo_url in repo_list:
        try:
            chains = mine_commit_chains(
                repo_source=repo_url,
                max_commits=max_commits_per_repo,
                max_chains=max_chains_per_repo,
                verify=verify,
            )
            all_chains.extend(chains)
            repo_stats.append(
                {
                    "repo": repo_url,
                    "chains_extracted": len(chains),
                    "status": "ok",
                }
            )
        except Exception as exc:
            repo_stats.append(
                {
                    "repo": repo_url,
                    "chains_extracted": 0,
                    "status": f"error: {exc}",
                }
            )

    return all_chains, repo_stats
