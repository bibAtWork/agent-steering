#!/usr/bin/env python3
"""For the review of new tests: which other tests already run every line a new test runs.

    python3 scripts/lang/test_overlap.py [base]

Runs the tests with coverage recorded per test, then lists for each test added since `base` (default: the
merge-base with the upstream branch) the tests that cover all of its lines in src/. A hint for the review,
never a verdict: two tests can run the same lines and check different behaviour. Behaviour-driven scenarios
are not listed.
"""
import os
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "lang"))
sys.path.insert(0, str(ROOT / "scripts" / "quality"))

import overlap  # noqa: E402

WORK = ROOT / "build" / "overlap"
DEFINITION = re.compile(r"^\s*(?:async\s+)?def (test_\w+)\s*\(")


def added_in_diff(diff):
    """(file stem, test name) of every test function a unified diff adds."""
    found, stem = set(), None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            stem = Path(line[4:].strip()).stem
        elif line.startswith("+") and stem:
            match = DEFINITION.match(line[1:])
            if match:
                found.add((stem, match.group(1)))
    return found


def defined_in(path, text):
    """(file stem, test name) of every test function of a file."""
    return {(Path(path).stem, match.group(1)) for match in map(DEFINITION.match, text.splitlines()) if match}


def test_of(context):
    """The (file stem, test name) a coverage context stands for, for example tests.unit.test_a.test_b."""
    parts = context.split(".")
    return (parts[-2], parts[-1]) if len(parts) > 1 else ("", parts[-1])


def git(*arguments):
    done = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def new_tests(base):
    found = added_in_diff(git("diff", "-U0", base, "--", "tests"))
    for path in git("ls-files", "--others", "--exclude-standard", "--", "tests").splitlines():
        if path.endswith(".py"):
            found |= defined_in(path, (ROOT / path).read_text(encoding="utf-8"))
    return found


def lines_by_test(data_file):
    from coverage import CoverageData  # only present inside the tools environment

    data = CoverageData(basename=str(data_file))
    data.read()
    lines = {}
    for measured in data.measured_files():
        for line, contexts in data.contexts_by_lineno(measured).items():
            for context in contexts:
                if context:
                    lines.setdefault(test_of(context), set()).add((os.path.relpath(measured, ROOT), line))
    return lines


def report(base):
    new = new_tests(base)
    if not new:
        print("no test added since", base)
        return 0
    for line in overlap.describe(overlap.overlaps(lines_by_test(WORK / "data"), new), "line"):
        print(line)
    return 0


def main():
    import verify

    if sys.argv[1:2] == ["--report"]:
        return report(sys.argv[2])
    base = (sys.argv[1] if len(sys.argv) > 1 else git("merge-base", "HEAD", "@{upstream}").strip()
            or git("merge-base", "HEAD", "origin/HEAD").strip() or "HEAD")
    WORK.mkdir(parents=True, exist_ok=True)
    (WORK / "data").unlink(missing_ok=True)
    rcfile = WORK / "coveragerc"
    rcfile.write_text("[run]\nsource = src\ndynamic_context = test_function\n"
                      f"data_file = {(WORK / 'data').as_posix()}\n", encoding="utf-8")
    # Recording per test needs the tracing core.
    env = dict(verify.environment(), COVERAGE_CORE="ctrace")
    status = verify.run(["python", "-m", "coverage", "run", f"--rcfile={rcfile}", "-m", "pytest", "-q",
                         "-c", "config/pytest.ini", "--rootdir=.", "tests", "--ignore=tests/architecture"], env)
    if status != 0:
        print("the tests failed; fix them first", file=sys.stderr)
        return status
    return verify.run(["python", "scripts/lang/test_overlap.py", "--report", base], env)


if __name__ == "__main__":
    sys.exit(main())
