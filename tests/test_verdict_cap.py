"""
Kumü — a good fit does not recommend a poor player by itself
=============================================================

    python3 tests/test_verdict_cap.py

A centre-back in the 10th percentile of his position came out "RECOMMENDED -
Proceed with negotiations", because the verdict read the fit score and nothing
else. Below the 25th percentile the verdict now stops at conditional, and the
report says that it was held back and why.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))
os.environ.setdefault("DATABASE_URL", "sqlite://")

from app.services.scouting_report_generator import ScoutingReportGenerator  # noqa: E402
from test_absences import CLUB, player  # noqa: E402


class TheVerdictIsCappedByRank(unittest.TestCase):

    def summary(self, score, index, peers=100):
        g = ScoutingReportGenerator()
        g._index_peers = lambda *a, **k: [float(i) for i in range(peers)]
        return g.generate_executive_summary(player(
            match_score=score,
            performance_index=None if index is None else {"value": index, "scaled": True}), CLUB)

    def test_a_low_rank_stops_at_conditional_and_says_why(self):
        for score, was in ((77.6, "recommended"), (92.0, "strongly recommended")):
            s = self.summary(score, 10.0)
            self.assertEqual(s["recommendation"], "CONDITIONALLY RECOMMENDED")
            self.assertEqual(s["action"], "Proceed with caution, address concerns")
            self.assertIn("would read %s" % was, s["verdict_basis"])
            self.assertIn("10th percentile", s["verdict_basis"])
            self.assertIn("conditionally recommended", s["executive_statement"])
            self.assertEqual(s["match_score"], score, "the fit itself is not touched")

    def test_the_line_is_the_25th_as_printed(self):
        self.assertEqual(self.summary(77.6, 24.0)["recommendation"], "CONDITIONALLY RECOMMENDED")
        s = self.summary(77.6, 25.0)
        self.assertEqual((s["recommendation"], s["verdict_basis"]), ("RECOMMENDED", None))

    def test_it_only_ever_lowers(self):
        for score, verdict in ((70.0, "CONDITIONALLY RECOMMENDED"), (50.0, "NOT RECOMMENDED"), (None, None)):
            s = self.summary(score, 10.0)
            self.assertEqual((s["recommendation"], s["verdict_basis"]), (verdict, None))

    def test_no_rank_means_no_cap(self):
        """Too few peers, or no index: nothing was measured to hold it back."""
        for s in (self.summary(77.6, 1.0, peers=3), self.summary(77.6, None)):
            self.assertEqual((s["recommendation"], s["verdict_basis"]), ("RECOMMENDED", None))


if __name__ == "__main__":
    unittest.main(verbosity=2)
