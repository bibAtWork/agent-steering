"""Owner decision: in-code suppressions are allowed only with a written reason (scripts/lang/suppressions.py)."""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "templates/java-gradle/scripts/lang/suppressions.py"


class SuppressionsTest(unittest.TestCase):
    def check(self, java):
        with tempfile.TemporaryDirectory() as root:
            source = Path(root, "src/main/java/com/example/A.java")
            source.parent.mkdir(parents=True)
            source.write_text(java)
            return subprocess.run([sys.executable, str(SCRIPT), root], capture_output=True, text=True)

    def assertAccepted(self, java):
        result = self.check(java)
        self.assertEqual(result.returncode, 0, result.stderr)
        return result

    def assertRejected(self, java):
        result = self.check(java)
        self.assertEqual(result.returncode, 1, result.stdout)
        self.assertIn("need a reason", result.stderr)
        self.assertIn("A.java:", result.stderr)

    def test_code_without_suppressions_passes_silently(self):
        self.assertEqual(self.assertAccepted("class A {}\n").stdout, "")

    def test_suppression_without_reason_fails(self):
        self.assertRejected('class A {\n  @SuppressWarnings("NullAway")\n  void a() {}\n}\n')
        self.assertRejected('class A {\n  // CHECKSTYLE.SUPPRESS: AbbreviationAsWordInName\n  int aURL;\n}\n')
        self.assertRejected('@edu.umd.cs.findbugs.annotations.SuppressFBWarnings("EI_EXPOSE_REP")\nclass A {}\n')

    def test_reason_must_say_something(self):
        self.assertRejected('class A {\n  @SuppressWarnings("unchecked") // Reason: legacy\n  void a() {}\n}\n')

    def test_reason_on_the_same_line(self):
        result = self.assertAccepted(
            'class A {\n  @SuppressWarnings("unchecked") // Reason: raw type from the payment SDK\n  void a() {}\n}\n')
        self.assertIn("1 in-code suppression(s), each with a reason", result.stdout)

    def test_reason_in_the_comment_lines_above_even_across_annotations(self):
        self.assertAccepted('class A {\n  // Reason: the field name is fixed by the external XML schema\n'
                            '  // CHECKSTYLE.SUPPRESS: AbbreviationAsWordInName\n  int aURL;\n}\n')
        self.assertAccepted('class A {\n  /* Reason: overridden lifecycle hook is called by the framework */\n'
                            '  @Override\n  @SuppressWarnings("NullAway")\n  public String toString() { return ""; }\n}\n')

    def test_reason_does_not_carry_over_code(self):
        self.assertRejected('class A {\n  // Reason: the field name is fixed by the external XML schema\n'
                            '  int b;\n  @SuppressWarnings("NullAway")\n  void a() {}\n}\n')

    def test_spotbugs_justification_counts_as_reason(self):
        self.assertAccepted('@SuppressFBWarnings(\n    value = "EI_EXPOSE_REP",\n'
                            '    justification = "immutable view returned by the library")\nclass A {}\n')
        self.assertRejected('@SuppressFBWarnings(value = "EI_EXPOSE_REP", justification = "")\nclass A {}\n')


if __name__ == "__main__":
    unittest.main()
