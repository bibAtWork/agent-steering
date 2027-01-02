"""Tests for templates/java-gradle/scripts/lang/results.py with synthetic Gradle, JUnit and Cucumber output."""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "templates/java-gradle/scripts/lang/results.py"

LOG_OK = """> Task :qualityGateSelfCheck UP-TO-DATE
> Task :compileJava
> Task :qualityGateSelfCheck
> Task :formatCheck
> Task :checkstyleMain
> Task :checkstyleTest
> Task :test
> Task :jacocoTestCoverageVerification
> Task :spotbugsMain
> Task :pitest
BUILD SUCCESSFUL
"""

JUNIT = """<testsuite name="{cls}">
  <testcase classname="{cls}" name="{name}">{failure}</testcase>
</testsuite>"""

STEPS = """package com.example.bdd;

public class OrderSteps {{
  @{keyword}("the order is {{string}} within {{int}} s")
  public void theOrderIsWithin(String status, int seconds) {{
  }}
}}
"""

MESSAGES = [
    {"gherkinDocument": {"feature": {"name": "Placing an order"}}},
    {"pickle": {"id": "p1", "name": "Payment provider times out", "uri": "features/order.feature",
                "tags": [{"name": "@reliability"}, {"name": "@QA-R1"}],
                "steps": [{"id": "ps1", "text": "the order is \"payment pending\" within 2 s", "type": "Outcome"}]}},
    {"stepDefinition": {"id": "sd1", "pattern": {"source": "the order is {string} within {int} s"},
                        "sourceReference": {"javaMethod": {"className": "com.example.bdd.OrderSteps",
                                                           "methodName": "theOrderIsWithin"}}}},
    {"testCase": {"id": "c1", "pickleId": "p1",
                  "testSteps": [{"id": "ts1", "pickleStepId": "ps1", "stepDefinitionIds": ["sd1"]}]}},
    {"testCaseStarted": {"id": "s1", "testCaseId": "c1"}},
    {"testStepFinished": {"testCaseStartedId": "s1", "testStepResult": {"status": "PASSED"}}},
]


class JavaResultsTest(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="results-test-"))
        (self.root / "scripts/lang").mkdir(parents=True)
        shutil.copy(SCRIPT, self.root / "scripts/lang/results.py")
        self.junit = self.root / "build/test-results/test"
        self.junit.mkdir(parents=True)
        self.case("architecture.ArchitectureTest", "NO_PACKAGE_CYCLES")
        self.case("com.example.OrderTest", "newOrderIsNew()")
        self.case("Placing an order", "Payment provider times out")
        self.messages(MESSAGES)
        self.steps("Then")

    def steps(self, keyword):
        source = self.root / "src/test/java/com/example/bdd/OrderSteps.java"
        source.parent.mkdir(parents=True, exist_ok=True)
        source.write_text(STEPS.format(keyword=keyword))

    def tearDown(self):
        shutil.rmtree(self.root, ignore_errors=True)

    def case(self, cls, name, failed=False, skipped=False):
        failure = "<failure message='boom'/>" if failed else "<skipped/>" if skipped else ""
        (self.junit / f"TEST-{cls}-{len(list(self.junit.iterdir()))}.xml").write_text(
            JUNIT.format(cls=cls, name=name, failure=failure))

    def messages(self, envelopes):
        folder = self.root / "build/cucumber"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "run.ndjson").write_text("\n".join(json.dumps(e) for e in envelopes) + "\n")

    def run_results(self, log=LOG_OK):
        (self.root / "gradle.log").write_text(log)
        subprocess.run([sys.executable, str(self.root / "scripts/lang/results.py"), str(self.root / "gradle.log")],
                       check=True)
        folder = self.root / "build/verify/results"
        return {path.name: path.read_text().strip() for path in folder.iterdir()}

    def test_all_pass(self):
        results = self.run_results()
        self.assertTrue(all(value.startswith("pass") for value in results.values()), results)
        self.assertEqual(set(results), {"FF-SEC-INSTALL", "FF-MNT-FORMAT", "FF-MNT-STYLE", "FF-MNT-COVERAGE", "FF-MNT-ARCHITECTURE",
                                        "FF-FUN-TESTS", "FF-FUN-ACCEPTANCE", "FF-MNT-MUTATION", "FF-SEC-SAST",
                                        "FF-REL-NULLNESS"})
        gherkin = json.loads((self.root / "build/verify/gherkin.json").read_text())
        self.assertEqual(gherkin[0]["tags"], ["@reliability", "@QA-R1"])
        self.assertEqual(gherkin[0]["status"], "PASSED")
        self.assertIn("pass 1 tests", results["FF-FUN-TESTS"])  # acceptance case not counted twice

    def test_build_code_must_be_approved(self):
        log = LOG_OK + " - build code not approved: processor org.example:gen (config/build-code.txt)\n"
        self.assertEqual(self.run_results(log)["FF-SEC-INSTALL"],
                         "fail not approved in config/build-code.txt: processor org.example:gen")
        without = LOG_OK.replace("> Task :qualityGateSelfCheck\n", "")
        self.assertTrue(self.run_results(without)["FF-SEC-INSTALL"].startswith("fail"))

    def test_failed_and_skipped_tasks(self):
        log = LOG_OK.replace("> Task :checkstyleTest", "> Task :checkstyleTest FAILED").replace(
            "> Task :jacocoTestCoverageVerification", "> Task :jacocoTestCoverageVerification SKIPPED")
        results = self.run_results(log)
        self.assertTrue(results["FF-MNT-STYLE"].startswith("fail checkstyleTest failed"))
        self.assertTrue(results["FF-MNT-COVERAGE"].startswith("fail"))
        self.assertTrue(results["FF-MNT-FORMAT"].startswith("pass"))

    def test_coverage_detail(self):
        log = LOG_OK.replace("> Task :jacocoTestCoverageVerification", "> Task :jacocoTestCoverageVerification FAILED")
        log += "Rule violated for bundle sample: lines covered ratio is 0.61, but expected minimum is 0.80\n"
        self.assertIn("0.61", self.run_results(log)["FF-MNT-COVERAGE"])

    def test_phase_3_checks(self):  # G4-G6
        log = LOG_OK.replace("> Task :pitest", "> Task :pitest FAILED").replace(
            "> Task :spotbugsMain", "> Task :spotbugsMain FAILED").replace("> Task :compileJava", "> Task :compileJava FAILED")
        log += "Mutation score of 45 is below threshold of 70\n"
        results = self.run_results(log)
        self.assertIn("45 is below threshold", results["FF-MNT-MUTATION"])
        self.assertTrue(results["FF-SEC-SAST"].startswith("fail spotbugsMain failed"))
        self.assertTrue(results["FF-REL-NULLNESS"].startswith("fail compileJava failed"))

    def test_mutation_switched_off_is_reported_as_skipped(self):
        import os
        os.environ["PITEST_SCOPE"] = "off"
        try:
            results = self.run_results(LOG_OK.replace("> Task :pitest\n", ""))
        finally:
            del os.environ["PITEST_SCOPE"]
        self.assertTrue(results["FF-MNT-MUTATION"].startswith("skipped mutation testing is off"))

    def test_local_mutation_scope_is_reported(self):  # N6
        import os
        os.environ["PITEST_SCOPE"] = "none"
        try:
            results = self.run_results(LOG_OK.replace("> Task :pitest\n", ""))
        finally:
            del os.environ["PITEST_SCOPE"]
        self.assertTrue(results["FF-MNT-MUTATION"].startswith("pass no production class changed"))

    def test_no_source_on_test_or_coverage_fails(self):  # N3
        log = LOG_OK.replace("> Task :test\n", "> Task :test NO-SOURCE\n").replace(
            "> Task :jacocoTestCoverageVerification", "> Task :jacocoTestCoverageVerification NO-SOURCE")
        results = self.run_results(log)
        self.assertIn("no-source", results["FF-FUN-TESTS"])
        self.assertTrue(results["FF-MNT-COVERAGE"].startswith("fail"))

    def test_test_task_not_run_fails_test_checks(self):
        results = self.run_results(LOG_OK.replace("> Task :test\n", ""))
        for check in ("FF-MNT-ARCHITECTURE", "FF-FUN-TESTS", "FF-FUN-ACCEPTANCE"):
            self.assertIn("did not run", results[check])

    def test_failing_unit_and_architecture_tests(self):
        self.case("com.example.OrderTest", "broken()", failed=True)
        self.case("architecture.ArchitectureTest", "LAYERS", failed=True)
        results = self.run_results()
        self.assertIn("broken()", results["FF-FUN-TESTS"])
        self.assertIn("LAYERS", results["FF-MNT-ARCHITECTURE"])

    def test_vacuous_then_steps_fail_acceptance(self):  # N5
        self.case("architecture.StepDefinitionTest", "THEN_STEPS_ASSERT", failed=True)
        results = self.run_results()
        self.assertIn("assert nothing", results["FF-FUN-ACCEPTANCE"])
        self.assertTrue(results["FF-MNT-ARCHITECTURE"].startswith("fail"))

    def test_skipped_tests_are_visible_and_not_all(self):  # round 3 (#6)
        self.case("com.example.OrderTest", "disabledOne()", skipped=True)
        results = self.run_results()
        self.assertIn("1 skipped", results["FF-FUN-TESTS"])
        self.assertTrue(results["FF-FUN-TESTS"].startswith("pass 1 tests"))
        shutil.rmtree(self.junit)
        self.junit.mkdir()
        self.case("architecture.ArchitectureTest", "NO_PACKAGE_CYCLES")
        self.case("com.example.OrderTest", "a()", skipped=True)
        self.assertTrue(self.run_results()["FF-FUN-TESTS"].startswith("fail"), "only skipped tests ran")

    def test_style_check_with_nothing_to_check_fails_when_there_is_code(self):  # round 3 (#9)
        log = LOG_OK.replace("> Task :checkstyleMain\n", "> Task :checkstyleMain NO-SOURCE\n")
        self.assertTrue(self.run_results(log)["FF-MNT-STYLE"].startswith("pass"), "no main code: nothing to check")
        main = self.root / "src/main/java/com/example/A.java"
        main.parent.mkdir(parents=True)
        main.write_text("class A {}\n")
        self.assertIn("no-source", self.run_results(log)["FF-MNT-STYLE"])

    def test_then_step_implemented_by_another_keyword_fails(self):  # round 3 (#10)
        self.assertTrue(self.run_results()["FF-FUN-ACCEPTANCE"].startswith("pass"))
        self.steps("Given")
        result = self.run_results()["FF-FUN-ACCEPTANCE"]
        self.assertTrue(result.startswith("fail"), result)
        self.assertIn("@Given", result)

    def test_then_steps_need_step_types(self):  # round 3 (#10): fail closed on old Cucumber messages
        old = [dict(m) for m in MESSAGES]
        old[1] = {"pickle": dict(MESSAGES[1]["pickle"], steps=[{"id": "ps1", "text": "x"}])}
        self.messages(old)
        self.assertIn("step types", self.run_results()["FF-FUN-ACCEPTANCE"])

    def test_failing_scenario(self):
        failing = [dict(m) for m in MESSAGES]
        failing[-1] = {"testStepFinished": {"testCaseStartedId": "s1", "testStepResult": {"status": "FAILED"}}}
        self.messages(failing)
        results = self.run_results()
        self.assertIn("Payment provider times out", results["FF-FUN-ACCEPTANCE"])
        gherkin = json.loads((self.root / "build/verify/gherkin.json").read_text())
        self.assertEqual(gherkin[0]["status"], "FAILED")

    def test_missing_cucumber_output_fails_acceptance(self):
        shutil.rmtree(self.root / "build/cucumber")
        self.assertIn("no Cucumber messages", self.run_results()["FF-FUN-ACCEPTANCE"])


if __name__ == "__main__":
    unittest.main()
