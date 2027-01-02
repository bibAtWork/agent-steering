"""Tests for templates/python/scripts/lang/test_overlap.py."""
import importlib.util
import sys
import unittest
from pathlib import Path

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"
sys.path.insert(0, str(TEMPLATES / "common/scripts/quality"))
import overlap  # noqa: E402


def load(name, language):
    spec = importlib.util.spec_from_file_location(name, TEMPLATES / language / "scripts/lang/test_overlap.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


python, java = load("overlap_python", "python"), load("overlap_java", "java-gradle")

DIFF = """--- a/tests/unit/test_order.py
+++ b/tests/unit/test_order.py
@@ -1,0 +2,3 @@
+def test_new() -> None:
+    async def helper(): ...
+    # def test_commented() is no test
-def test_removed() -> None:
"""


class OverlapTest(unittest.TestCase):
    def test_only_added_test_functions_are_new(self):
        self.assertEqual(python.added_in_diff(DIFF), {("test_order", "test_new")})
        self.assertEqual(python.defined_in("tests/unit/test_a.py", "async def test_x() -> None:\n    ...\n"),
                         {("test_a", "test_x")})

    def test_a_context_names_its_test(self):
        self.assertEqual(python.test_of("tests.unit.test_order.test_new"), ("test_order", "test_new"))

    def test_a_test_is_covered_only_when_one_other_test_runs_all_its_lines(self):
        lines = {("t", "new"): {("src/a.py", 1), ("src/a.py", 2)},
                 ("t", "wide"): {("src/a.py", 1), ("src/a.py", 2), ("src/a.py", 3)},
                 ("t", "half"): {("src/a.py", 1)}}
        self.assertEqual(overlap.overlaps(lines, {("t", "new")}), {("t", "new"): [("t", "wide")]})
        del lines[("t", "wide")]
        self.assertEqual(overlap.overlaps(lines, {("t", "new")}), {("t", "new"): []})

    def test_a_test_that_ran_nothing_is_said_to(self):
        self.assertEqual(overlap.overlaps({}, {("t", "new")}), {("t", "new"): None})
        self.assertIn("runs no production code", overlap.describe({("t", "new"): None}, "line")[0])

    def test_added_java_methods_are_found_with_their_class(self):
        diff = ("+++ b/src/test/java/a/OrderTest.java\n+  @Test\n+  void paysOnce() {}\n"
                "+  // void commented()\n-  void removed() {}\n+++ b/README.md\n+void notJava() {}\n")
        self.assertEqual(java.added_in_diff(diff), {("a.OrderTest", "paysOnce")})

    def test_java_records_join_nested_classes_and_repeated_runs(self):
        text = "a.T\tm\ta/O#1\na.T$Nested\tm\ta/O#2\na.T\tn\t\n"
        self.assertEqual(java.records(text), {("a.T", "m"): {"a/O#1", "a/O#2"}, ("a.T", "n"): set()})


if __name__ == "__main__":
    unittest.main()
