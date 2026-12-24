"""An approved scenario is only as strong as its Then steps: each must assert. Architect-approvable.

pytest-bdd matches a "Then" line only with a @then step, so checking @then functions covers every Then line,
as long as nothing is declared with @step, which matches any line.
"""

import ast
from pathlib import Path

TESTS = Path(__file__).resolve().parents[1]
FAILS = {"raises", "fail"}


def decorators(function: ast.FunctionDef) -> set[str]:
    names = set()
    for decorator in function.decorator_list:
        target = decorator.func if isinstance(decorator, ast.Call) else decorator
        names.add(target.attr if isinstance(target, ast.Attribute) else getattr(target, "id", ""))
    return names


def asserts(function: ast.FunctionDef, local: dict[str, ast.FunctionDef], depth: int = 2) -> bool:
    for node in ast.walk(function):
        if isinstance(node, ast.Assert):
            return True
        if not isinstance(node, ast.Call):
            continue
        called = node.func
        if isinstance(called, ast.Attribute) and isinstance(called.value, ast.Name):
            fails = called.value.id == "pytest" and called.attr in FAILS
        else:
            helper = local.get(called.id) if isinstance(called, ast.Name) else None
            fails = depth > 0 and helper is not None and asserts(helper, local, depth - 1)
        if fails:
            return True
    return False


def step_problems(source: str, name: str) -> list[str]:
    functions = [node for node in ast.walk(ast.parse(source)) if isinstance(node, ast.FunctionDef)]
    local = {function.name: function for function in functions}
    problems = []
    for function in functions:
        used = decorators(function)
        if "step" in used:
            problems.append(f"{name}: {function.name} uses @step; say @given, @when or @then")
        if "then" in used and not asserts(function, local):
            problems.append(f"{name}: {function.name} asserts nothing")
    return problems


def test_then_steps_assert() -> None:
    problems: list[str] = []
    for file in sorted(TESTS.rglob("*.py")):
        if file.parent.name != "architecture":
            problems += step_problems(file.read_text(encoding="utf-8"), file.name)
    assert problems == []
