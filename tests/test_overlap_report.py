"""Tests for templates/python/scripts/lang/test_overlap.py."""
import importlib.util
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "templates/python/scripts/lang/test_overlap.py"
spec = importlib.util.spec_from_file_location("overlap_report", SCRIPT)
overlap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(overlap)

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
        self.assertEqual(overlap.added_in_diff(DIFF), {("test_order", "test_new")})
        self.assertEqual(overlap.defined_in("tests/unit/test_a.py", "async def test_x() -> None:\n    ...\n"),
                         {("test_a", "test_x")})

    def test_a_context_names_its_test(self):
        self.assertEqual(overlap.test_of("tests.unit.test_order.test_new"), ("test_order", "test_new"))

    def test_a_test_is_covered_only_when_one_other_test_runs_all_its_lines(self):
        lines = {("t", "new"): {("src/a.py", 1), ("src/a.py", 2)},
                 ("t", "wide"): {("src/a.py", 1), ("src/a.py", 2), ("src/a.py", 3)},
                 ("t", "half"): {("src/a.py", 1)}}
        self.assertEqual(overlap.overlaps(lines, {("t", "new")}), {("t", "new"): [("t", "wide")]})
        del lines[("t", "wide")]
        self.assertEqual(overlap.overlaps(lines, {("t", "new")}), {("t", "new"): []})

    def test_a_test_that_ran_nothing_is_said_to(self):
        self.assertEqual(overlap.overlaps({}, {("t", "new")}), {("t", "new"): None})


if __name__ == "__main__":
    unittest.main()
