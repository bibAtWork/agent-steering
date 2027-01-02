#!/usr/bin/env python3
"""Mutation testing with cosmic-ray on a copy of the project.

Usage: mutation.py <minimum score in percent> <file or folder under src>...
cosmic-ray changes source files in place, so it works on a copy under build/: an interrupted run never leaves
a mutant in the project. Its configuration is generated here, so no project file can narrow what is mutated.
"""
import json
import os
import shutil
import subprocess
import sys

sys.dont_write_bytecode = True

ROOT = os.path.realpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
WORK = os.path.join(ROOT, "build", "mutation")
COPY_SKIP = shutil.ignore_patterns(".git", "build", ".venv", "__pycache__")
# `int | None` in an annotation is not behaviour: mutating its "|" yields mutants no test can tell apart.
EXCLUDED_OPERATORS = ["core/ReplaceBinaryOperator_BitOr_.*"]


def config_text(modules, python, timeout=600):
    command = (f"{python} -m pytest -c config/pytest.ini --rootdir=. -x -q tests --ignore=tests/architecture")
    return "\n".join([
        "[cosmic-ray]",
        f"module-path = {json.dumps(modules)}",
        f"timeout = {float(timeout)}",
        "excluded-modules = []",
        f"test-command = {json.dumps(command)}",
        "",
        "[cosmic-ray.distributor]",
        'name = "local"',
        "",
        "[cosmic-ray.filters.operators-filter]",
        f"exclude-operators = {json.dumps(EXCLUDED_OPERATORS)}",
        ""])


def score(dump):
    """(killed, survived, survivor descriptions) of a `cosmic-ray dump`: one [work item, result] per line."""
    killed, survivors = 0, []
    for line in dump.splitlines():
        if not line.strip():
            continue
        item, result = json.loads(line)
        if result is None:
            survivors.append("not run: " + describe(item))  # an unfinished run is not a killed mutant
        elif result.get("worker_outcome") == "skipped":
            continue
        elif result.get("test_outcome") == "killed":
            killed += 1
        else:
            survivors.append(describe(item))
    return killed, len(survivors), survivors


def describe(item):
    mutation = (item.get("mutations") or [{}])[0]
    start = mutation.get("start_pos") or ["?"]
    return f"{mutation.get('module_path')}:{start[0]} {mutation.get('operator_name')}"


def tool(*command, hint=""):
    done = subprocess.run(command, cwd=WORK, capture_output=True, text=True,
                          env=dict(os.environ, PYTHONPATH=os.path.join(WORK, "src"), PYTHONDONTWRITEBYTECODE="1"))
    if done.returncode != 0:
        print(done.stdout + done.stderr, file=sys.stderr)
        raise SystemExit(f"{command[0]} {command[1]} failed{hint}")
    return done.stdout


def main():
    minimum, timeout, modules = float(sys.argv[1]), float(sys.argv[2]), sys.argv[3:]
    shutil.rmtree(WORK, ignore_errors=True)
    shutil.copytree(ROOT, WORK, ignore=COPY_SKIP, symlinks=True)
    with open(os.path.join(WORK, "cosmic-ray.toml"), "w", encoding="utf-8") as handle:
        handle.write(config_text(modules, sys.executable, timeout))
    # Without a passing unmutated run, every mutant would look killed.
    tool("cosmic-ray", "baseline", "cosmic-ray.toml", hint=": the tests must exist and pass on the unchanged code")
    tool("cosmic-ray", "init", "cosmic-ray.toml", "session.sqlite")
    tool("cr-filter-operators", "session.sqlite", "cosmic-ray.toml")
    tool("cr-filter-pragma", "session.sqlite")
    tool("cosmic-ray", "exec", "cosmic-ray.toml", "session.sqlite")
    killed, survived, survivors = score(tool("cosmic-ray", "dump", "session.sqlite"))
    total = killed + survived
    if total == 0:
        print("mutation testing: the code has nothing to mutate")
        return 0
    percent = 100.0 * killed / total
    print(f"mutation score {percent:.0f} % ({killed} of {total} mutants killed, minimum {minimum:g} %)")
    if percent < minimum:
        print("surviving mutants:\n  " + "\n  ".join(survivors[:30]), file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
