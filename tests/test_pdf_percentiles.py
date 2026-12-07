"""
Kumü — the percentile chart reads the percentiles the report actually has
=========================================================================

    python3 tests/test_pdf_percentiles.py

The PDF drew a bar per metric percentile - except it looked for
`percentile_rankings`, `percentiles` or `metric_percentiles` in the
statistical overview, and the generator produces none of those. The
per-metric percentiles live under `position_specific_analysis`, one block
per category. So every lookup missed and the chart fell through to its last
resort: a single "Overall" bar from the league comparison. A percentile
chart with one bar.

It now reads position_specific_analysis, keeps the flat-block lookup as a
fallback for reports stored before (still opened by GET /{id}), and keeps
the single Overall bar as the last resort.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))

from app.services.pdf_generator import PDFReportGenerator  # noqa: E402


class ThePercentileChartReadsPositionSpecificAnalysis(unittest.TestCase):

    def setUp(self):
        self.g = PDFReportGenerator()

    def _real(self):
        return {"statistical_overview": {"position_specific_analysis": {
            "passing": {"completion_rate": {"percentile": 82},
                        "key_passes": {"percentile": None}},
            "defending": {"tackles": {"percentile": 45},
                          "interceptions": {"percentile": 60}},
        }}}

    def test_every_measured_metric_becomes_a_bar(self):
        got = dict(self.g._percentiles_from(self._real()))
        self.assertEqual(got.get("Completion rate"), 82)
        self.assertEqual(got.get("Tackles"), 45)
        self.assertEqual(got.get("Interceptions"), 60)

    def test_it_is_more_than_the_single_overall_bar(self):
        """The defect: three real percentiles present, one Overall bar drawn."""
        got = self.g._percentiles_from(self._real())
        self.assertGreater(len(got), 1)
        self.assertNotEqual([n for n, _ in got], ["Overall"])

    def test_a_metric_with_no_benchmark_is_left_out_not_zeroed(self):
        names = [n for n, _ in self.g._percentiles_from(self._real())]
        self.assertNotIn("Key passes", names)

    def test_an_older_flat_block_still_works(self):
        rd = {"statistical_overview": {"percentile_rankings": {
            "x": {"percentile": 70}}}}
        self.assertEqual(self.g._percentiles_from(rd), [("X", 70)])

    def test_the_overall_bar_is_the_last_resort(self):
        rd = {"comparison_analysis": {"league_comparison": {
            "league_percentile": 55}}}
        self.assertEqual(self.g._percentiles_from(rd), [("Overall", 55)])

    def test_nothing_to_show_is_empty(self):
        self.assertEqual(self.g._percentiles_from({}), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
