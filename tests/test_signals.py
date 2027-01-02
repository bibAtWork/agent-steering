"""Tests for templates/common/scripts/quality/signals.py: it must be able to report a missing signal."""
import sys
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1] / "templates/common/scripts/quality"
sys.path.insert(0, str(SCRIPTS))
import signals  # noqa: E402

PAGE = """# HELP orders_total Orders. Not in_help_only.
# TYPE orders_total counter
orders_total{state="paid"} 3
# TYPE latency_seconds histogram
latency_seconds_bucket{le="1"} 2
queue_depth 0
"""
CATALOGUE = {"attributes": [{"scenarios": [{"id": "QA-R2", "monitored_by": ["orders_total", "latency_seconds"]},
                                           {"id": "QA-R3", "monitored_by": ["queue_depth", "orders"]}]}]}


class SignalsTest(unittest.TestCase):
    def test_types_and_samples_are_exposed_and_help_text_is_not(self):
        self.assertEqual(signals.exposed(PAGE),
                         {"orders_total", "latency_seconds", "latency_seconds_bucket", "queue_depth"})

    def test_a_part_of_a_name_does_not_count(self):
        self.assertEqual(signals.missing(signals.declared(CATALOGUE), PAGE), ["missing: orders (QA-R3)"])

    def test_everything_is_missing_from_an_empty_page(self):
        self.assertEqual(len(signals.missing(signals.declared(CATALOGUE), "")), 4)


if __name__ == "__main__":
    unittest.main()
