"""Tests for templates/common/scripts/quality/opengrep_gate.py: the gate must be able to fail."""
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "templates/common/scripts/quality/opengrep_gate.py"
spec = importlib.util.spec_from_file_location("opengrep_gate", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def finding(severity="ERROR", confidence="HIGH", category="security"):
    metadata = {"confidence": confidence, "category": category}
    metadata = {key: value for key, value in metadata.items() if value is not None}
    return {"check_id": "a.b.rule", "path": "src/a.py", "start": {"line": 3},
            "extra": {"severity": severity, "metadata": metadata}}


def report(*results, errors=(), skipped=(), scanned=("src/a.py",)):
    return {"results": list(results), "errors": list(errors), "skipped_rules": list(skipped),
            "paths": {"scanned": list(scanned)}}


class OpengrepGateTest(unittest.TestCase):
    def found(self, result, expected=("src/a.py",)):
        return gate.problems(result, set(expected), "WARNING", "MEDIUM")

    def test_a_clean_scan_passes(self):
        self.assertEqual(self.found(report()), [])

    def test_a_finding_at_the_limits_blocks(self):
        self.assertEqual(self.found(report(finding("WARNING", "MEDIUM"))), ["WARNING rule src/a.py:3"])

    def test_findings_below_either_limit_or_not_about_security_pass(self):
        for result in (finding("INFO"), finding(confidence="LOW"), finding(category="style")):
            self.assertEqual(self.found(report(result)), [])

    def test_what_a_rule_does_not_say_counts_against_the_code(self):
        self.assertEqual(len(self.found(report(finding(severity=None, confidence=None, category=None)))), 1)

    def test_errors_skipped_rules_and_files_not_scanned_fail(self):
        self.assertIn("scanner error", self.found(report(errors=[{"message": "broke"}]))[0])
        self.assertIn("rule skipped", self.found(report(skipped=["r"]))[0])
        self.assertEqual(self.found(report(scanned=())), ["not scanned: src/a.py"])
        self.assertEqual(self.found(report(scanned=()), expected=()), ["no source file found to scan"])

    def test_a_missing_threshold_is_an_error(self):
        with self.assertRaises(ValueError):
            gate.threshold("other=1\n", "opengrep.min.severity")


if __name__ == "__main__":
    unittest.main()
