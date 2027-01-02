"""Tests for the pure rules of templates/python/scripts/lang: what each must catch, and what must not pass."""

import importlib.util
import json
import sys
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
LANG = Path(__file__).resolve().parents[1] / "templates/python/scripts/lang"


def load(name):
    spec = importlib.util.spec_from_file_location(f"python_{name}", LANG / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


verify, mutation, suppressions = load("verify"), load("mutation"), load("suppressions")


def case(failed=False, skipped=False):
    return {"class": "tests.unit.test_a", "name": "test_a", "failed": failed, "skipped": skipped}


class GroupResults(unittest.TestCase):
    def test_no_tests_is_not_a_pass(self):
        self.assertTrue(verify.group_result([], "no tests ran").startswith("fail"))

    def test_only_skipped_tests_is_not_a_pass(self):
        self.assertTrue(verify.group_result([case(skipped=True)], "no tests ran").startswith("fail"))

    def test_a_failure_fails(self):
        self.assertTrue(verify.group_result([case(), case(failed=True)], "none").startswith("fail 1 of 2"))

    def test_pass_counts_skips(self):
        self.assertEqual("pass 1 tests, 1 skipped (each skip needs a written reason)",
                         verify.group_result([case(), case(skipped=True)], "none"))

    def test_a_crash_without_a_failed_test_is_a_problem(self):
        self.assertIsNotNone(verify.pytest_problem(3, [case()]))
        self.assertIsNotNone(verify.pytest_problem(1, [case()]))
        self.assertIsNone(verify.pytest_problem(1, [case(failed=True)]))
        self.assertIsNone(verify.pytest_problem(0, [case()]))
        self.assertIsNone(verify.pytest_problem(5, []))
        self.assertIsNotNone(verify.pytest_problem(5, [case()]))


class Acceptance(unittest.TestCase):
    RUN = {"uri": "tests/features/a.feature", "name": "A", "status": "PASSED", "tags": []}
    SCENARIOS = [("tests/features/a.feature", "A")]

    def test_passes_when_every_scenario_ran(self):
        self.assertEqual("pass 1 scenarios", verify.acceptance_result([self.RUN], self.SCENARIOS, []))

    def test_a_scenario_that_did_not_run_fails(self):
        scenarios = [*self.SCENARIOS, ("tests/features/b.feature", "B")]
        self.assertIn("did not run", verify.acceptance_result([self.RUN], scenarios, []))

    def test_a_skipped_scenario_fails(self):
        run = dict(self.RUN, status="SKIPPED")
        self.assertTrue(verify.acceptance_result([run], self.SCENARIOS, []).startswith("fail"))


class CodeLocations(unittest.TestCase):
    def test_code_where_no_check_looks(self):
        files = ["src/shop/a.py", "tests/test_a.py", "tools/x.py", "src/other/b.py", "src/shop/a.pyi"]
        problems = verify.misplaced_code(files, "shop")
        self.assertEqual(["tools/x.py", "src/other/b.py", "src/shop/a.pyi"],
                         [problem.split(":")[0] for problem in problems])

    def test_a_missing_root_package_is_a_problem(self):
        self.assertTrue(verify.misplaced_code([], ""))


class MutationScore(unittest.TestCase):
    ITEM = {"mutations": [{"module_path": "src/a.py", "start_pos": [3, 0], "operator_name": "op"}]}

    def dump(self, *results):
        return "\n".join(json.dumps([self.ITEM, result]) for result in results)

    def test_counts_killed_and_survivors(self):
        killed, survived, names = mutation.score(self.dump({"test_outcome": "killed"},
                                                           {"test_outcome": "survived"}))
        self.assertEqual((1, 1, ["src/a.py:3 op"]), (killed, survived, names))

    def test_an_unfinished_mutant_is_not_killed(self):
        self.assertEqual((0, 1), mutation.score(self.dump(None))[:2])

    def test_filtered_mutants_do_not_count(self):
        self.assertEqual((0, 0), mutation.score(self.dump({"worker_outcome": "skipped"}))[:2])

    def test_the_architecture_tests_do_not_kill_mutants(self):
        self.assertIn("--ignore=tests/architecture", mutation.config_text(["src/a"], "python"))
        self.assertIn("timeout = 600.0", mutation.config_text(["src/a"], "python"))
        self.assertIn("timeout = 90.0", mutation.config_text(["src/a"], "python", 90))


class Suppressions(unittest.TestCase):
    def outcome(self, source):
        found, missing, never = suppressions.check(source)
        return found, len(missing), len(never)

    def test_a_suppression_needs_a_reason(self):
        self.assertEqual((1, 1, 0), self.outcome("x = 1  # noqa: E501\n"))
        self.assertEqual((1, 0, 0), self.outcome("x = 1  # noqa: E501  # Reason: a long link below\n"))
        self.assertEqual((1, 0, 0), self.outcome("# Reason: the stub has no types\nimport a  # type: ignore[import]\n"))

    def test_suppressions_that_name_no_rule_are_never_accepted(self):
        for line in ("x = 1  # noqa\n", "x = 1  # type: ignore\n", "x = 1  # nosec\n",
                     "# ruff: noqa\n", "# mypy: ignore-errors\n", "# type: ignore[misc]\nx = 1\n"):
            self.assertEqual(1, self.outcome(line)[2], line)

    def test_skipped_tests_need_a_reason(self):
        self.assertEqual((1, 1, 0), self.outcome("@pytest.mark.skip\ndef test_a():\n    pass\n"))
        self.assertEqual((1, 0, 0),
                         self.outcome('@pytest.mark.skip(reason="waits for the provider")\ndef test_a():\n    pass\n'))
        self.assertEqual((1, 1, 0), self.outcome("def test_a():\n    pytest.skip('no')\n"))

    def test_text_inside_strings_is_not_a_suppression(self):
        self.assertEqual((0, 0, 0), self.outcome('x = "# noqa"\ny = "pytest.skip("\n'))


if __name__ == "__main__":
    unittest.main()
