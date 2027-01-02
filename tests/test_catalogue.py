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
        self.assertTrue({"FF-MNT-MUTATION", "FF-REL-NULLNESS", "FF-SEC-SAST", "FF-SEC-OPENGREP"} <= used)
        self.assertEqual(used, set(self.checks()))

    def test_ci_only_check_is_shown_but_not_required_locally(self):
        self.results()
        (self.repo / "build/verify/results/FF-SEC-OPENGREP").unlink(missing_ok=True)
        result = self.cli("report")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertIn("FF-SEC-OPENGREP: runs in CI only", result.stdout)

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

    def test_gherkin_measure_must_be_in_a_then_step(self):  # round 3 (#14)
        self.add_reliability_scenario()
        self.save()
        self.thresholds("payment.pending.max.seconds=2")
        self.feature("payment.feature", PAYMENT_FEATURE.replace(
            "Given the payment provider does not respond", "Given the payment provider fails 2 times").replace(
            "within 2 s", "within 30 s"))
        self.assertFails(self.cli("check"), "QA-R2", "Then")

    def test_gherkin_measure_in_an_outline_example(self):  # round 3 (#14)
        self.add_reliability_scenario()
        self.save()
        self.thresholds("payment.pending.max.seconds=2")
        self.feature("payment.feature", """Feature: Payment
  @QA-R2
  Scenario Outline: Payment provider times out
    Given the payment provider does not respond
    When a customer submits an order
    Then the order is "payment pending" within <limit> s

    Examples:
      | limit |
      | 2     |
""")
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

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
            "characteristics": ["Reliability / Fault tolerance"],
            "stimulus": "does not respond", "artifact": "order placement", "environment": "normal operation",
            "response": "the order is accepted as payment pending",
            "response_measure": "within {payment.pending.max.seconds} s",
            "gherkin": True, "fitness_functions": ["FF-FUN-ACCEPTANCE"],
            "monitored_by": ["orders_payment_pending_total"]})

    # ------------------------------------------------------------ ISO/IEC 25010:2023 characteristics

    def test_scenario_without_a_characteristic_fails(self):
        for value in (None, [], "Security"):
            self.catalogue = yaml.safe_load(self.saved)
            self.scenario("QA-S1")["characteristics"] = value
            self.save()
            self.assertFails(self.cli("check"), "QA-S1", "at least one ISO/IEC 25010:2023 characteristic")

    def test_unknown_characteristic_fails(self):
        for value, fragment in ((["Speed"], "'Speed' is not an ISO/IEC 25010:2023 characteristic"),
                                (["Usability"], "'Usability' is not"),
                                (["Security / Speed"], "'Speed' is not a sub-characteristic of Security"),
                                (["Security", "Reliability / Confidentiality"], "not a sub-characteristic")):
            self.scenario("QA-S1")["characteristics"] = value
            self.save()
            self.assertFails(self.cli("check"), "QA-S1", fragment)

    # ------------------------------------------------------------ watched in production

    def test_a_runtime_scenario_says_how_production_watches_it(self):
        self.feature("payment.feature", PAYMENT_FEATURE)
        self.set_threshold("payment.pending.max.seconds", "2")
        for changes, fragment in (({"monitored_by": None}, "or why there are none"),
                                  ({"monitored_by": []}, "list of metric names"),
                                  ({"monitored_by": ["two words"]}, "list of metric names"),
                                  ({"not_monitored": "x"}, "not both"),
                                  ({"monitored_by": None, "not_monitored": " "}, "needs a reason")):
            self.catalogue = yaml.safe_load(self.saved)
            self.add_reliability_scenario()
            scenario = self.scenario("QA-R2")
            scenario.update(changes)
            self.save()
            self.assertFails(self.cli("check"), "QA-R2", fragment)

    # ------------------------------------------------------------ trade-offs

    def test_a_complete_trade_off_passes_and_none_is_fine(self):
        self.scenario("QA-S1")["tradeoffs"] = [{"favours": "Security", "over": "Flexibility / Adaptability",
                                                "because": "a reason"}]
        self.save()
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_incomplete_or_unknown_trade_offs_fail(self):
        good = {"favours": "Security", "over": "Reliability", "because": "a reason"}
        for value, fragment in (([], "leave it out"), ("faster", "leave it out"),
                                ([{"favours": "Security", "over": "Reliability"}], "needs favours, over, because"),
                                ([dict(good, because=" ")], "needs favours, over, because"),
                                ([dict(good, extra=1)], "needs favours, over, because"),
                                ([dict(good, over="Speed")], "'Speed' is not"),
                                ([dict(good, over="Security")], "over another one")):
            self.scenario("QA-S1")["tradeoffs"] = value
            self.save()
            self.assertFails(self.cli("check"), "QA-S1", fragment)

    # ------------------------------------------------------------ proposed

    def test_proposed_features_are_listed_and_rejected(self):
        self.assertEqual(self.cli("proposed").returncode, 0)
        self.feature("refund.feature", "@proposed\nFeature: Refund\n  Scenario: Full refund\n    Given x\n")
        self.assertFails(self.cli("proposed"), "refund.feature")

    # ------------------------------------------------------------ threshold policy (owner decisions)

    def set_threshold(self, key, value, placeholder=False):
        lines = [line for line in self.thresholds_file.read_text().splitlines()
                 if not line.startswith(f"{key}=")]
        if placeholder:
            lines.append("# PLACEHOLDER")
        lines.append(f"{key}={value}")
        self.thresholds_file.write_text("\n".join(lines) + "\n")

    def test_harness_defaults_are_the_owner_decisions(self):
        text = self.thresholds_file.read_text()
        for line in ("security.trivy.severity=CRITICAL,HIGH", "coverage.line.minimum=0.70",
                     "mutation.score.minimum=70", "sast.min.confidence=MEDIUM",
                     "opengrep.min.severity=WARNING"):
            self.assertIn(line, text)
        self.assertNotIn("OPEN DECISION", text)

    def test_projects_may_tighten_harness_thresholds(self):
        for key, value in (("coverage.line.minimum", "0.90"), ("mutation.score.minimum", "85"),
                           ("opengrep.min.severity", "INFO"), ("sast.min.confidence", "LOW"),
                           ("security.trivy.severity", "CRITICAL,HIGH,MEDIUM")):
            self.thresholds_file.write_text(self.saved_thresholds)
            self.set_threshold(key, value)
            result = self.cli("check")
            self.assertEqual(result.returncode, 0, f"{key}={value}: {result.stdout}")

    def test_projects_may_not_loosen_harness_thresholds(self):
        for key, value, fragment in (("coverage.line.minimum", "0.69", "below the harness minimum 0.70"),
                                     ("mutation.score.minimum", "50", "below the harness minimum 70"),
                                     ("opengrep.min.severity", "ERROR", "must be one of INFO,WARNING"),
                                     ("sast.min.confidence", "HIGH", "must be one of LOW,MEDIUM"),
                                     ("security.trivy.severity", "CRITICAL", "must include CRITICAL,HIGH"),
                                     ("coverage.line.minimum", "high", "is not a number")):
            self.thresholds_file.write_text(self.saved_thresholds)
            self.set_threshold(key, value)
            self.assertFails(self.cli("check"), key, fragment)

    def test_missing_harness_threshold_fails(self):
        self.thresholds_file.write_text("\n".join(
            line for line in self.saved_thresholds.splitlines() if not line.startswith("mutation.score.minimum=")))
        self.assertFails(self.cli("check"), "mutation.score.minimum is missing")

    def test_harness_threshold_cannot_be_a_placeholder(self):
        self.set_threshold("coverage.line.minimum", "0.70", placeholder=True)
        self.assertFails(self.cli("check"), "cannot be a PLACEHOLDER")

    def test_project_placeholder_warns_but_passes(self):
        self.set_threshold("payment.pending.max.seconds", "2", placeholder=True)
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertIn("payment.pending.max.seconds=2 is a PLACEHOLDER", result.stderr)
        self.results()
        report = self.cli("report")
        self.assertEqual(report.returncode, 0, report.stdout)
        self.assertIn("is a PLACEHOLDER", report.stdout)

    def test_decided_project_threshold_does_not_warn(self):
        self.set_threshold("payment.pending.max.seconds", "2")
        result = self.cli("check")
        self.assertEqual(result.returncode, 0, result.stdout)
        self.assertNotIn("payment.pending.max.seconds", result.stderr)

    def test_policy_files_are_human_only(self):
        for policy in ("scripts/quality/policy.txt", "scripts/lang/policy.txt"):
            self.assertTrue((self.repo / policy).is_file(), policy)
            self.assertEqual(self.guard("write", {"file_path": policy}, True, "Write"), BLOCK)

    # ------------------------------------------------------------ report

    def test_report_passes_and_lists_attributes_by_priority(self):
        self.results()
        result = self.cli("report")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertLess(result.stdout.index("Security"), result.stdout.index("Maintainability"))
        self.assertIn("QA-S1", result.stdout)
        self.assertIn("0.70", result.stdout)  # threshold placeholder resolved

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

    def test_partial_tag_edit_cannot_approve(self):  # round 3 (#7)
        tool_input = {"file_path": str(self.folder / "draft.feature"), "old_string": "proposed",
                      "new_string": "reviewed"}
        self.assertEqual(self.guard("write", tool_input, True, "Edit"), ASK)
        tool_input = {"command": "str_replace", "path": f"{FEATURES}/draft.feature", "old_str": "@proposed",
                      "new_str": "@proposed @QA-R2"}
        self.assertEqual(self.guard("write", tool_input, False, "fs_write"), ALLOW)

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
