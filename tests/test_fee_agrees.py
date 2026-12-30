"""
Kumü: one player, one fee, whichever page asks
==============================================

    python3 tests/test_fee_agrees.py

A production report on N. Pijnaker for Al Hilal said "nothing here could
score affordability" and "comfortably within budget" on the same page. The
report estimated a fee where the source carried none; the matcher did not.
It also valued him on the Belgian scale, because "Saudi Pro League" contains
"pro league" and that alias, being longer, beat "saudi".
"""

import os
import sys
import unittest
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "backend"))

from app.core import markets  # noqa: E402
from app.services.player_team_matcher import PlayerTeamMatcher  # noqa: E402
from app.services.scouting_report_generator import (  # noqa: E402
    ScoutingReportGenerator,
)


def player(**over):
    base = dict(id=1, name="N. Pijnaker", age=26, position="CB",
                market_value=None, metrics={}, performance_history=[],
                performance_index={"value": 56.0})
    base.update(over)
    return SimpleNamespace(**base)


TEAM = SimpleNamespace(id=2, name="Al Hilal", league="Saudi Pro League",
                       country="Saudi Arabia", budget=250_000_000,
                       formation="4-2-3-1", playing_style={},
                       requirements={"positions": ["CB"]})


class FakeDB:
    """Serves one player and one club; the origin query is patched."""

    def __init__(self, p):
        self.rows = {"Player": p, "Team": TEAM}

    def query(self, model):
        row = self.rows[model.__name__]
        q = mock.MagicMock()
        q.filter.return_value = q
        q.first.return_value = row
        return q


def origin(league, country, kind="club"):
    return mock.patch.object(markets, "player_origin", return_value={
        "league": league, "country": country, "team_type": kind})


A_LEAGUE = ("A-League Men", "Australia")


class EachProLeagueIsItsOwnMarket(unittest.TestCase):
    def test_the_saudi_league_is_saudi(self):
        for country in ("Saudi Arabia", None):
            self.assertEqual(markets.market_of("Saudi Pro League", country),
                             "saudi_pro_league")

    def test_the_belgian_league_still_resolves(self):
        for league, country in (("Pro League", "Belgium"),
                                ("Belgian Pro League", None),
                                ("Jupiler Pro League", None)):
            self.assertEqual(markets.market_of(league, country),
                             "belgian_pro_league")

    def test_a_pro_league_nobody_priced_is_unknown(self):
        self.assertIsNone(markets.market_of("UAE Pro League",
                                            "United Arab Emirates"))


class TheMatcherAndTheReportReadOneFee(unittest.TestCase):
    def test_same_estimate(self):
        with origin(*A_LEAGUE):
            fee = markets.fee_for(None, player())
        report = ScoutingReportGenerator()._market_value({
            "market_value": None, "performance_index": {"value": 56.0},
            "market_anchor": markets.anchor_for("a_league")})
        self.assertEqual(fee, 700_000)
        self.assertEqual(fee, report)

    def test_affordability_is_scored_from_the_estimate(self):
        p = player()
        with origin(*A_LEAGUE):
            fit = PlayerTeamMatcher().calculate_fit_score(FakeDB(p), 1, 2, [1])
        self.assertEqual(fit["breakdown"]["financial_fit"], 100.0)
        self.assertNotIn("financial_fit", fit["components_missing"])

    def test_a_declared_price_wins(self):
        self.assertEqual(markets.fee_for(None, player(market_value=3e6)), 3e6)

    def test_nothing_to_price_from_stays_absent(self):
        with origin(*A_LEAGUE):
            self.assertIsNone(markets.fee_for(
                None, player(performance_index=None)))
        with origin("Liga Que No Existe", "Narnia"):
            self.assertIsNone(markets.fee_for(None, player()))
            fit = PlayerTeamMatcher().calculate_fit_score(
                FakeDB(player()), 1, 2, [1])
        self.assertIn("financial_fit", fit["components_missing"])


if __name__ == "__main__":
    unittest.main()
