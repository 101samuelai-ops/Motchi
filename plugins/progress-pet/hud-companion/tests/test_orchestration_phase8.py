"""Phase 8 tests: reproducible efficiency & reliability qualification report."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[2] / "skills/completion-pet/scripts"
if str(SCRIPTS) not in sys.path:
    sys.path.insert(0, str(SCRIPTS))

from motchi_orchestration.qualification import run_qualification_report  # noqa: E402


class Phase8QualificationTests(unittest.TestCase):
    def test_qualification_report_contains_required_labels_metrics_and_disclosure(self) -> None:
        report = run_qualification_report(warm_samples=20, cold_samples=10)
        self.assertEqual(report["label"]["source"], "fixture")
        self.assertEqual(report["label"]["modes"], ["warm", "cold"])
        self.assertIn("Architectural comparison only", report["comparison_disclosure"])
        self.assertTrue(report["commands"])
        self.assertTrue(report["raw_event_id_samples"])
        self.assertEqual(report["sample_sizes"], {"warm": 20, "cold": 10})

        warm = report["latency_reports"]["warm_fixture"]
        cold = report["latency_reports"]["cold_fixture"]
        self.assertEqual(warm["metrics"]["end_to_end"]["sample_count"], 20)
        self.assertEqual(cold["metrics"]["end_to_end"]["sample_count"], 10)
        self.assertGreater(cold["metrics"]["end_to_end"]["p50_ms"], warm["metrics"]["end_to_end"]["p50_ms"])

        self.assertEqual(report["babeltele_vs_canonical"]["encoding"], "babeltele")
        self.assertTrue(report["babeltele_vs_canonical"]["comparisons"])
        self.assertEqual(report["reliability"]["completions_with_revision_bound_evidence_pct"], 100.0)


if __name__ == "__main__":
    unittest.main()
