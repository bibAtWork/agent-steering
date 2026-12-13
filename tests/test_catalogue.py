"""Tests for the quality attribute catalogue (G1-G3): consistency, per-QA report, @proposed.

Run: python3 -m unittest discover -s tests (needs PyYAML, like the installed verify.sh).
"""
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_guard import ALLOW, ASK, BLOCK, InstalledRepo, run  # noqa: E402

FEATURES = "src/test/resources/features"


class CatalogueTest(InstalledRepo):
    def setUp(self):
        self.catalogue_file = self.repo / "quality/attributes.yaml"
        self.saved = self.catalogue_file.read_text()
        self.thresholds_file = self.repo / "quality/thresholds.properties"
        self.saved_thresholds = self.thresholds_file.read_text()
        self.catalogue = yaml.safe_load(self.saved)
        shutil.rmtree(self.repo / "build", ignore_errors=True)
        shutil.rmtree(self.repo / FEATURES, ignore_errors=True)
        (self.repo / FEATURES).mkdir(parents=True)

    def tearDown(self):
        self.catalogue_file.write_text(self.saved)
        self.thresholds_file.write_text(self.saved_thresholds)
        shutil.rmtree(self.repo / FEATURES, ignore_errors=True)
        (self.repo / FEATURES).mkdir(parents=True)

    def cli(self, *args):
        return run([sys.executable, str(self.repo / "scripts/quality/catalogue.py"), *args], cwd=self.repo,
                   check=False)

    def save(self):
        self.catalogue_file.write_text(yaml.safe_dump(self.catalogue, sort_keys=False))

    def attribute(self, attribute_id):
        return next(a for a in self.catalogue["attributes"] if a["id"] == attribute_id)

    def scenario(self, scenario_id):
        return next(s for a in self.catalogue["attributes"] for s in a["scenarios"] if s["id"] == scenario_id)

    def feature(self, name, text):
        (self.repo / FEATURES / name).write_text(text)

    def checks(self):
        ids = []
        for registry in ("scripts/checks.txt", "scripts/lang/checks.txt"):
            for line in (self.repo / registry).read_text().splitlines():
                if line.strip() and not line.startswith("#"):
                    ids.append(line.split()[0])
        return ids

    def results(self, overrides=None, gherkin=()):
        folder = self.repo / "build/verify/results"
        folder.mkdir(parents=True, exist_ok=True)
        for check in self.checks():
            (folder / check).write_text((overrides or {}).get(check, "pass") + "\n")
        (self.repo / "build/verify/gherkin.json").write_text(json.dumps(list(gherkin)))

    def assertFails(self, result, *fragments):
        self.assertNotEqual(result.returncode, 0, result.stdout)
        for fragment in fragments:
            self.assertIn(fragment, result.stdout + result.stderr)

    # ------------------------------------------------------------ check

    def test_starter_catalogue_is_consistent_with_the_installed_checks(self):
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_priorities_follow_the_owner_decision(self):
        order = [a["name"] for a in sorted(self.catalogue["attributes"], key=lambda a: a["priority"])]
        self.assertEqual(order[:3], ["Security", "Reliability", "Maintainability"])

    def test_starter_registers_the_phase_3_checks(self):  # G4-G6: every new check serves a QA
        used = {check for a in self.catalogue["attributes"] for s in a["scenarios"] for check in s["fitness_functions"]}
        self.assertTrue({"FF-MNT-MUTATION", "FF-REL-NULLNESS", "FF-SEC-SAST", "FF-SEC-CODEQL"} <= used)
        self.assertEqual(used, set(self.checks()))

    def test_ci_only_check_is_shown_but_not_required_locally(self):
        self.results()
        (self.repo / "build/verify/results/FF-SEC-CODEQL").unlink(missing_ok=True)
        result = self.cli("report")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("FF-SEC-CODEQL: runs in CI only", result.stdout)

    def test_scenario_with_unknown_check_fails(self):
        self.scenario("QA-S1")["fitness_functions"] = ["FF-DOES-NOT-EXIST"]
        self.save()
        self.assertFails(self.cli("check"), "FF-DOES-NOT-EXIST")

    def test_check_without_quality_attribute_fails(self):
        self.scenario("QA-S1")["fitness_functions"] = ["FF-SEC-DEPENDENCIES"]
        self.save()
        self.assertFails(self.cli("check"), "FF-SEC-SECRETS", "no quality attribute")

    def test_quality_attribute_without_scenario_fails(self):
        self.catalogue["attributes"].append({"id": "PERF", "name": "Performance efficiency", "priority": 9,
                                             "scenarios": []})
        self.save()
        self.assertFails(self.cli("check"), "PERF")

    def test_scenario_needs_all_six_parts(self):
        del self.scenario("QA-S1")["stimulus"]
        self.save()
        self.assertFails(self.cli("check"), "QA-S1", "stimulus")

    def test_response_measure_must_be_measurable(self):
        self.scenario("QA-S1")["response_measure"] = "as few secrets as possible"
        self.save()
        self.assertFails(self.cli("check"), "QA-S1", "measurable")

    def test_hard_coded_number_fails(self):  # N4: numbers live in thresholds.properties
        self.scenario("QA-S1")["response_measure"] = "version 2 of the API"
        self.save()
        self.assertFails(self.cli("check"), "QA-S1", "hard-coded")

    def test_placeholder_must_be_used_by_the_verifying_check(self):  # N4
        self.scenario("QA-S1")["response_measure"] = "0 secrets and line coverage >= {coverage.line.minimum}"
        self.save()
        self.assertFails(self.cli("check"), "QA-S1", "coverage.line.minimum", "not used")

    def test_gherkin_measure_must_match_the_feature(self):  # N4: catalogue and feature cannot disagree
        self.add_reliability_scenario()
        self.save()
        self.feature("payment.feature", PAYMENT_FEATURE)
        self.thresholds("payment.pending.max.seconds=2")
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.thresholds("payment.pending.max.seconds=1")
        self.assertFails(self.cli("check"), "QA-R2", "payment.feature", "1")

    def thresholds(self, line):
        self.thresholds_file.write_text(self.saved_thresholds + "\n" + line + "\n")

    def test_threshold_placeholder_must_exist(self):
        self.scenario("QA-M3")["response_measure"] = "line coverage >= {coverage.branch.minimum}"
        self.save()
        self.assertFails(self.cli("check"), "coverage.branch.minimum")

    def test_name_must_be_an_iso_25010_characteristic(self):
        self.attribute("MNT")["name"] = "Beauty"
        self.save()
        self.assertFails(self.cli("check"), "Beauty", "25010")

    def test_priorities_must_be_unique(self):
        self.attribute("MNT")["priority"] = self.attribute("SEC")["priority"]
        self.save()
        self.assertFails(self.cli("check"), "priority")

    def test_gherkin_scenario_must_exist(self):
        self.add_reliability_scenario()
        self.save()
        self.thresholds("payment.pending.max.seconds=2")
        self.assertFails(self.cli("check"), "QA-R2", "Gherkin")
        self.feature("payment.feature", PAYMENT_FEATURE)
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_unknown_qa_tag_in_a_feature_fails(self):
        self.feature("payment.feature", PAYMENT_FEATURE)
        self.assertFails(self.cli("check"), "@QA-R2")

    def add_reliability_scenario(self):
        self.attribute("REL")["scenarios"].append({
            "id": "QA-R2", "title": "Payment provider times out", "source": "payment provider",
            "stimulus": "does not respond", "artifact": "order placement", "environment": "normal operation",
            "response": "the order is accepted as payment pending",
            "response_measure": "within {payment.pending.max.seconds} s",
            "gherkin": True, "fitness_functions": ["FF-FUN-ACCEPTANCE"]})

    # ------------------------------------------------------------ proposed

    def test_proposed_features_are_listed_and_rejected(self):
        self.assertEqual(self.cli("proposed").returncode, 0)
        self.feature("refund.feature", "@proposed\nFeature: Refund\n  Scenario: Full refund\n    Given x\n")
        self.assertFails(self.cli("proposed"), "refund.feature")

    # ------------------------------------------------------------ report

    def test_report_passes_and_lists_attributes_by_priority(self):
        self.results()
        result = self.cli("report")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLess(result.stdout.index("Security"), result.stdout.index("Maintainability"))
        self.assertIn("QA-S1", result.stdout)
        self.assertIn("0.80", result.stdout)  # threshold placeholder resolved

    def test_report_fails_on_a_failing_check_and_names_the_attribute(self):
        self.results({"FF-MNT-COVERAGE": "fail line coverage 0.42"})
        result = self.cli("report")
        self.assertFails(result, "FF-MNT-COVERAGE", "0.42")
        self.assertRegex(result.stdout, r"Maintainability\s+FAIL")
        self.assertRegex(result.stdout, r"Security\s+PASS")

    def test_report_fails_when_a_check_did_not_run(self):
        self.results()
        (self.repo / "build/verify/results/FF-SEC-SECRETS").unlink()
        self.assertFails(self.cli("report"), "FF-SEC-SECRETS", "not run")

    def test_human_skip_is_reported_but_does_not_fail(self):
        self.results({"FF-SEC-SECRETS": "skipped SKIP_SECURITY=1", "FF-SEC-DEPENDENCIES": "skipped SKIP_SECURITY=1"})
        result = self.cli("report")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("SKIPPED", result.stdout)

    def test_report_uses_gherkin_results_for_qa_scenarios(self):
        self.add_reliability_scenario()
        self.save()
        self.thresholds("payment.pending.max.seconds=2")
        self.feature("payment.feature", PAYMENT_FEATURE)
        passed = [{"name": "Payment provider times out", "uri": "features/payment.feature",
                   "tags": ["@reliability", "@QA-R2"], "status": "PASSED"}]
        self.results(gherkin=passed)
        self.assertEqual(self.cli("report").returncode, 0)
        self.results(gherkin=[dict(passed[0], status="FAILED")])
        result = self.cli("report")
        self.assertFails(result, "QA-R2")
        self.assertRegex(result.stdout, r"Reliability\s+FAIL")


PAYMENT_FEATURE = """@reliability
Feature: Placing an order when the payment provider fails

  @QA-R2
  Scenario: Payment provider times out
    Given the payment provider does not respond
    When a customer submits an order
    Then the order is "payment pending" within 2 s
"""


class FeatureGuardTest(InstalledRepo):  # G3
    def setUp(self):
        self.folder = self.repo / FEATURES
        self.folder.mkdir(parents=True, exist_ok=True)
        (self.folder / "approved.feature").write_text("Feature: Approved\n  Scenario: A\n    Given a\n")
        (self.folder / "draft.feature").write_text("@proposed\nFeature: Draft\n  Scenario: B\n    Given b\n")

    def write(self, name, content=None, old=None, can_ask=True):
        tool_input = {"file_path": str(self.folder / name)}
        if content is not None:
            tool_input["content"] = content
        if old is not None:
            tool_input.update(old_string=old, new_string="x")
        return self.guard("write", tool_input, can_ask, "Write" if old is None else "Edit")

    def test_new_proposed_feature_is_allowed(self):
        self.assertEqual(self.write("new.feature", "@proposed @QA-R1\nFeature: New\n"), ALLOW)

    def test_new_feature_without_proposed_tag_needs_approval(self):
        self.assertEqual(self.write("new.feature", "Feature: New\n"), ASK)
        self.assertEqual(self.write("new.feature", "Feature: New\n", can_ask=False), BLOCK)

    def test_tag_in_a_scenario_does_not_make_the_file_proposed(self):
        self.assertEqual(self.write("new.feature", "Feature: New\n  @proposed\n  Scenario: S\n"), ASK)

    def test_approved_feature_cannot_be_changed_without_approval(self):
        self.assertEqual(self.write("approved.feature", old="Given a"), ASK)
        self.assertEqual(self.write("approved.feature", "@proposed\nFeature: Approved\n"), ASK)

    def test_proposed_feature_can_be_edited_but_not_approved(self):
        self.assertEqual(self.write("draft.feature", old="Given b"), ALLOW)
        self.assertEqual(self.write("draft.feature", old="@proposed"), ASK)
        self.assertEqual(self.write("draft.feature", "Feature: Draft\n"), ASK)

    def test_kiro_fs_write_payload(self):
        tool_input = {"command": "create", "path": f"{FEATURES}/k.feature", "file_text": "@proposed\nFeature: K\n"}
        self.assertEqual(self.guard("write", tool_input, False, "fs_write"), ALLOW)
        tool_input = {"command": "str_replace", "path": f"{FEATURES}/approved.feature", "old_str": "a",
                      "new_str": "b"}
        self.assertEqual(self.guard("write", tool_input, False, "fs_write"), BLOCK)

    def test_shell_writes_to_features_need_approval(self):
        self.assertEqual(self.guard("shell", {"command": f"echo x >> {FEATURES}/approved.feature"}, True, "Bash"),
                         ASK)

    def test_catalogue_needs_approval(self):
        self.assertEqual(self.guard("write", {"file_path": "quality/attributes.yaml"}, True, "Write"), ASK)


if __name__ == "__main__":
    unittest.main()
