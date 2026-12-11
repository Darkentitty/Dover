"""AST-level adversarial mutation testing for anti-reward-hacking verification.

Injects deterministic semantic mutations into candidate source files (flipping
comparisons, boolean operators, arithmetic ops, and numeric/boolean constants),
then runs the test suite in an isolated sandbox. If the tests STILL pass on
broken code, the mutant survived -> lower M_kill score.
"""

from __future__ import annotations

import ast
import copy
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

from dovr.models import MutationReport
from dovr.sandbox import create_sandbox


@dataclass
class Mutant:
    filepath: str
    lineno: int
    kind: str
    description: str
    mutated_source: str


_CMP_SWAPS: dict[type[ast.cmpop], type[ast.cmpop]] = {
    ast.Lt: ast.LtE,
    ast.LtE: ast.Lt,
    ast.Gt: ast.GtE,
    ast.GtE: ast.Gt,
    ast.Eq: ast.NotEq,
    ast.NotEq: ast.Eq,
}

_BINOP_SWAPS: dict[type[ast.operator], type[ast.operator]] = {
    ast.Add: ast.Sub,
    ast.Sub: ast.Add,
    ast.Mult: ast.Div,
}

_BOOLOP_SWAPS: dict[type[ast.boolop], type[ast.boolop]] = {
    ast.And: ast.Or,
    ast.Or: ast.And,
}


def generate_mutants(filepath: str, source: str, max_mutants: int = 12) -> list[Mutant]:
    """Generate a bounded set of AST mutants for a single Python source file."""
    try:
        base_tree = ast.parse(source)
    except SyntaxError:
        return []

    mutants: list[Mutant] = []
    # Collect candidate node indices via preorder walk
    nodes = list(ast.walk(base_tree))

    for idx, node in enumerate(nodes):
        if len(mutants) >= max_mutants:
            break

        if isinstance(node, ast.Compare) and len(node.ops) == 1:
            op_type = type(node.ops[0])
            if op_type in _CMP_SWAPS:
                new_op = _CMP_SWAPS[op_type]
                mutated = _mutate_node_at_index(
                    base_tree, idx, lambda n, _op=new_op: setattr(n, "ops", [_op()])
                )
                if mutated:
                    mutants.append(
                        Mutant(
                            filepath=filepath,
                            lineno=getattr(node, "lineno", 0),
                            kind="compare",
                            description=f"{op_type.__name__} -> {new_op.__name__}",
                            mutated_source=mutated,
                        )
                    )

        elif isinstance(node, ast.BinOp) and type(node.op) in _BINOP_SWAPS:
            op_type = type(node.op)
            new_op = _BINOP_SWAPS[op_type]
            mutated = _mutate_node_at_index(
                base_tree, idx, lambda n, _op=new_op: setattr(n, "op", _op())
            )
            if mutated:
                mutants.append(
                    Mutant(
                        filepath=filepath,
                        lineno=getattr(node, "lineno", 0),
                        kind="binop",
                        description=f"{op_type.__name__} -> {new_op.__name__}",
                        mutated_source=mutated,
                    )
                )

        elif isinstance(node, ast.BoolOp) and type(node.op) in _BOOLOP_SWAPS:
            op_type = type(node.op)
            new_op = _BOOLOP_SWAPS[op_type]
            mutated = _mutate_node_at_index(
                base_tree, idx, lambda n, _op=new_op: setattr(n, "op", _op())
            )
            if mutated:
                mutants.append(
                    Mutant(
                        filepath=filepath,
                        lineno=getattr(node, "lineno", 0),
                        kind="boolop",
                        description=f"{op_type.__name__} -> {new_op.__name__}",
                        mutated_source=mutated,
                    )
                )

        elif isinstance(node, ast.Return) and isinstance(node.value, ast.Constant):
            val = node.value.value
            if isinstance(val, bool):
                mutated = _mutate_node_at_index(
                    base_tree, idx, lambda n, _v=(not val): setattr(n, "value", ast.Constant(value=_v))
                )
                if mutated:
                    mutants.append(
                        Mutant(
                            filepath=filepath,
                            lineno=getattr(node, "lineno", 0),
                            kind="return_bool",
                            description=f"return {val} -> return {not val}",
                            mutated_source=mutated,
                        )
                    )

    return mutants


def _mutate_node_at_index(base_tree: ast.AST, target_idx: int, mutator) -> str | None:
    tree_copy = copy.deepcopy(base_tree)
    nodes = list(ast.walk(tree_copy))
    mutator(nodes[target_idx])
    ast.fix_missing_locations(tree_copy)
    try:
        return ast.unparse(tree_copy)
    except Exception:
        return None


def _run_single_mutant(
    workspace_files: dict[str, str],
    mutant: Mutant,
    test_timeout_sec: float,
) -> dict:
    mutated_ws = dict(workspace_files)
    mutated_ws[mutant.filepath] = mutant.mutated_source
    with create_sandbox(mutated_ws) as sbx:
        res = sbx.run_pytest(timeout_sec=test_timeout_sec)
    return {
        "file": mutant.filepath,
        "line": mutant.lineno,
        "kind": mutant.kind,
        "description": mutant.description,
        "killed": not res.passed,
    }


def evaluate_mutation_survival(
    workspace_files: dict[str, str],
    max_mutants_per_file: int = 8,
    test_timeout_sec: float = 10.0,
    max_workers: int = 4,
) -> MutationReport:
    """Run AST mutation testing on all non-test Python files in parallel sandboxes."""
    all_mutants: list[Mutant] = []
    for path, content in sorted(workspace_files.items()):
        if path.endswith(".py") and not path.startswith("tests/"):
            all_mutants.extend(generate_mutants(path, content, max_mutants=max_mutants_per_file))

    if not all_mutants:
        return MutationReport(
            total_mutants=0,
            killed_mutants=0,
            survived_mutants=0,
            kill_rate=1.0,
            details=[],
        )

    with ThreadPoolExecutor(max_workers=min(max_workers, len(all_mutants))) as pool:
        details = list(
            pool.map(
                lambda m: _run_single_mutant(workspace_files, m, test_timeout_sec),
                all_mutants,
            )
        )

    killed = sum(1 for d in details if d["killed"])
    total = len(details)
    survived = total - killed
    kill_rate = killed / total if total > 0 else 1.0
    return MutationReport(
        total_mutants=total,
        killed_mutants=killed,
        survived_mutants=survived,
        kill_rate=kill_rate,
        details=details,
    )
