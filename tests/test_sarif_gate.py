"""Tests for templates/common/scripts/quality/sarif_gate.py (N7: CodeQL must be able to fail)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "templates/common/scripts/quality/sarif_gate.py"


def sarif(results, rules):
    return {"version": "2.1.0", "runs": [{
        "tool": {"driver": {"name": "CodeQL", "rules": []},
                 "extensions": [{"name": "codeql/java-queries", "rules": rules}]},
        "results": results}]}


RULES = [
    {"id": "java/sql-injection", "properties": {"security-severity": "8.8"}},
    {"id": "java/weak-cryptographic-algorithm", "properties": {"security-severity": "7.5"}},
    {"id": "java/unused-parameter", "properties": {}},
    {"id": "java/log-injection", "properties": {"security-severity": "6.1"}},
]


def finding(rule_id, suppressed=False):
    result = {"ruleId": rule_id, "message": {"text": f"{rule_id} found"},
              "locations": [{"physicalLocation": {"artifactLocation": {"uri": "src/main/java/A.java"},
                                                  "region": {"startLine": 7}}}]}
    if suppressed:
        result["suppressions"] = [{"kind": "external", "status": "accepted"}]
    return result


class SarifGateTest(unittest.TestCase):
    def gate(self, results, threshold="7.0"):
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "java.sarif").write_text(json.dumps(sarif(results, RULES)))
            return subprocess.run([sys.executable, str(SCRIPT), folder, threshold], capture_output=True, text=True)

    def test_high_severity_alert_fails(self):
        result = self.gate([finding("java/sql-injection")])
        self.assertEqual(result.returncode, 1)
        self.assertIn("java/sql-injection", result.stdout)
        self.assertIn("A.java:7", result.stdout)

    def test_alerts_below_the_threshold_pass(self):
        result = self.gate([finding("java/log-injection"), finding("java/unused-parameter")])
        self.assertEqual(result.returncode, 0, result.stdout)

    def test_threshold_comes_from_the_argument(self):
        self.assertEqual(self.gate([finding("java/log-injection")], threshold="6.0").returncode, 1)

    def test_accepted_suppressions_are_ignored(self):
        self.assertEqual(self.gate([finding("java/sql-injection", suppressed=True)]).returncode, 0)

    def test_suppression_without_status_counts_unless_in_source(self):  # round 3 (#11)
        external = finding("java/sql-injection")
        external["suppressions"] = [{"kind": "external"}]
        self.assertEqual(self.gate([external]).returncode, 1)
        in_source = finding("java/sql-injection")
        in_source["suppressions"] = [{"kind": "inSource"}]  # verify.sh requires a written reason in the code
        self.assertEqual(self.gate([in_source]).returncode, 0)
        rejected = finding("java/sql-injection")
        rejected["suppressions"] = [{"kind": "external", "status": "rejected"}]
        self.assertEqual(self.gate([rejected]).returncode, 1)

    def test_missing_sarif_fails(self):
        with tempfile.TemporaryDirectory() as folder:
            result = subprocess.run([sys.executable, str(SCRIPT), folder, "7.0"], capture_output=True, text=True)
        self.assertNotEqual(result.returncode, 0)


if __name__ == "__main__":
    unittest.main()
