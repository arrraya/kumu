"""
Kumü — a role leads only when it strictly beats every rival
===========================================================

    python3 tests/test_role_tie.py

Roles are compared as intervals: a role leads when the least it can finish
on is above the most any other can reach. The test was `floor >= ceiling`,
and `>=` let a role whose worst case merely TIES another's best case win -
and with complete data, where every interval collapses to a point, two
equal scores are exactly that tie. `max()` then broke it by dictionary
order, so "best role" came down to which role was defined first, the very
thing the interval comparison was built to end.

`>` makes an exact tie, and an interval that only touches another's ceiling,
decline instead - "No best role", naming the roles that could not be
separated, in a stable alphabetical order.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))

from app.services.scouting_report_generator import ScoutingReportGenerator  # noqa: E402


def _score(floor, ceiling):
    return {"score": floor, "assessable": 100, "floor": floor,
            "ceiling": ceiling, "factors": []}


class ARoleLeadsOnlyByStrictlyBeatingEveryRival(unittest.TestCase):

    def setUp(self):
        self.g = ScoutingReportGenerator()
        # A controlled role set: each role's "criteria" is just (floor, ceiling)
        # that the stubbed scorer reads back. ROLE_POSITION_MAP sends the
        # position to this group.
        self.g.ROLE_POSITION_MAP = {"CM": "mid"}
        self.g._score_role_from_definition = (
            lambda pd, crit: _score(crit[0], crit[1]))

    def assess(self, roles):
        self.g.ROLE_DEFINITIONS = {"mid": dict(roles)}
        return self.g._assess_role_suitability({"position": "CM"}, {})

    def test_an_exact_tie_with_complete_data_declines(self):
        """Two point-intervals at 80. Neither leads; dictionary order must
        not decide it."""
        r = self.assess([("Deep playmaker", (80, 80)),
                         ("Box to box", (80, 80))])
        self.assertIsNone(r["best_role"])
        self.assertIn("Box to box", r["basis"])
        self.assertIn("Deep playmaker", r["basis"])

    def test_the_order_of_definition_does_not_change_the_outcome(self):
        a = self.assess([("Box to box", (80, 80)), ("Deep playmaker", (80, 80))])
        b = self.assess([("Deep playmaker", (80, 80)), ("Box to box", (80, 80))])
        self.assertEqual(a["best_role"], b["best_role"])
        self.assertIsNone(a["best_role"])

    def test_a_worst_case_that_merely_touches_a_rivals_best_declines(self):
        """A floor 70, B ceiling 70: A could finish at 70 and B could reach
        70, so they could be equal. Not a lead."""
        r = self.assess([("A", (70, 90)), ("B", (50, 70))])
        self.assertIsNone(r["best_role"])

    def test_a_clear_winner_still_leads(self):
        r = self.assess([("Winner", (80, 80)), ("Loser", (70, 70))])
        self.assertEqual(r["best_role"], "Winner")

    def test_a_strict_interval_lead_still_leads(self):
        """A floor 75 is above B ceiling 70: A leads even on thin data."""
        r = self.assess([("A", (75, 85)), ("B", (50, 70))])
        self.assertEqual(r["best_role"], "A")

    def test_one_role_is_trivially_its_own_best(self):
        r = self.assess([("Only", (60, 90))])
        self.assertEqual(r["best_role"], "Only")


if __name__ == "__main__":
    unittest.main(verbosity=2)
