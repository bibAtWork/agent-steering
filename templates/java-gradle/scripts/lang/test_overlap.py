#!/usr/bin/env python3
"""For the review of new tests: which other tests already run everything a new test runs.

    python3 scripts/lang/test_overlap.py [base]

Runs the JUnit tests once with coverage recorded per test (Gradle task testOverlap), then lists for each test
added since `base` (default: the merge-base with the upstream branch) the tests that ran all of its branches of
the production code. A hint for the review, never a verdict: two tests can run the same code and check
different behaviour. Cucumber scenarios and architecture rules are not listed.
"""
import re
import subprocess
import sys
from pathlib import Path

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts" / "quality"))

import overlap  # noqa: E402

RECORDS = ROOT / "build" / "overlap" / "tests.tsv"
TESTS = "src/test/java"
METHOD = re.compile(r"^\s*(?:(?:public|protected|private|static|final)\s+)*void\s+(\w+)\s*\(")


def class_of(path):
    """The class a test source file declares, for example com.example.OrderTest."""
    return path.split(f"{TESTS}/", 1)[-1].removesuffix(".java").replace("/", ".")


def declared_in(path, lines):
    """(class, method name) of every void method among the lines of a file."""
    return {(class_of(path), match.group(1)) for match in map(METHOD.match, lines) if match}


def added_in_diff(diff):
    """(class, method name) of every void method a unified diff adds."""
    found, path = set(), None
    for line in diff.splitlines():
        if line.startswith("+++ "):
            path = line[4:].strip()
        elif line.startswith("+") and path and path.endswith(".java"):
            found |= declared_in(path, [line[1:]])
    return found


def records(text):
    """By (outer class, method name), the probes the test ran; the runs of a parameterized test add up."""
    found = {}
    for line in text.splitlines():
        name, method, probes = line.split("\t")
        found.setdefault((name.split("$")[0], method), set()).update(probe for probe in probes.split(",") if probe)
    return found


def git(*arguments):
    done = subprocess.run(["git", *arguments], cwd=ROOT, capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def added_methods(base):
    found = added_in_diff(git("diff", "-U0", base, "--", TESTS))
    for path in git("ls-files", "--others", "--exclude-standard", "--", TESTS).splitlines():
        if path.endswith(".java"):
            found |= declared_in(path, (ROOT / path).read_text(encoding="utf-8").splitlines())
    return found


def main():
    base = (sys.argv[1] if len(sys.argv) > 1 else git("merge-base", "HEAD", "@{upstream}").strip()
            or git("merge-base", "HEAD", "origin/HEAD").strip() or "HEAD")
    added = added_methods(base)
    if not added:
        print("no test added since", base)
        return 0
    RECORDS.unlink(missing_ok=True)
    if subprocess.call(["./gradlew", "--console=plain", "-q", "testOverlap"], cwd=ROOT) != 0:
        print("the tests failed; fix them first", file=sys.stderr)
        return 1
    ran = records(RECORDS.read_text(encoding="utf-8")) if RECORDS.is_file() else {}
    if not any(ran.values()):
        print("no coverage was recorded for any test", file=sys.stderr)
        return 1
    # Added methods that are no test (a helper, a lifecycle method) were not recorded.
    new = added & set(ran)
    if not new:
        print("no test added since", base)
        return 0
    for line in overlap.describe(overlap.overlaps(ran, new), "branch"):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
