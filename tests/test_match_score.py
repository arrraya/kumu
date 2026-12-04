"""
Kumü — a component nobody measured does not take the endpoint down
===================================================================

    python3 tests/test_match_score.py

`1ae15b6` stopped the matcher scoring an unmeasured component as a
neutral guess: a component with nothing to read now leaves the average
instead of entering it at full weight, and arrives in the breakdown as
None. That was the right change and it broke two things that had been
written when every component was guaranteed to be a float.

**The sort.** `generate_recommendation` ranked `breakdown.items()` to
name the strongest and weakest component. Sorting None against floats
raises TypeError, so `/matches/calculate` answered 500 for every player
whose data was incomplete - which is precisely the population the
matcher exists to be honest about.

**The schema.** `MatchScore` declared all five figures as non-null
floats, so even where the sort survived, a score the matcher had
computed honestly failed validation on the way out. Same shape as the
`overall_risk_level` defect: the generator declines, and the layer in
front of it declares the decline impossible.

`tests/smoke.py` caught both against production. A battery run before a
demo is the wrong place to find a 500 on a core endpoint, so they are
pinned here.

The overall figure is deliberately NOT nullable. The tactical component
reads the club's squad rather than the player's metrics, so the total
never loses every term, and the callers that rank and filter on it can
keep doing arithmetic.
"""
import os
import sys
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "backend"))

from app.schemas import match as match_schemas  # noqa: E402
from app.services.player_team_matcher import (  # noqa: E402
    Player,
    PlayerTeamMatcher,
    Team,
)

TODOS = ("tactical_fit", "performance_match", "financial_fit",
         "growth_potential")


def breakdown(**valores):
    """A breakdown with every key present, unmeasured ones as None."""
    return {clave: valores.get(clave) for clave in TODOS}


class TheRecommendationSurvivesAnUnmeasuredComponent(unittest.TestCase):

    def setUp(self):
        self.m = PlayerTeamMatcher()
        self.p = Player(player_id="1", name="Jugador de Prueba", age=25,
                        position="CM")
        self.t = Team(team_id="2", name="Club de Prueba", league="A-League",
                      budget=1_000_000)

    def decir(self, **valores):
        return self.m.generate_recommendation(self.p, self.t, {
            "overall_score": 70.0, "breakdown": breakdown(**valores)})

    def test_one_missing_component_does_not_raise(self):
        """The TypeError that answered 500. sorted() on a dict whose values
        mix None and float cannot order them."""
        dicho = self.decir(tactical_fit=80.0, performance_match=60.0,
                           financial_fit=70.0)
        self.assertIn("match", dicho)

    def test_three_missing_components_do_not_raise(self):
        self.assertIn("match", self.decir(tactical_fit=80.0))

    def test_it_names_what_could_not_be_read(self):
        dicho = self.decir(tactical_fit=80.0, performance_match=60.0)
        self.assertIn("financial fit", dicho)
        self.assertIn("growth potential", dicho)
        self.assertIn("2 of 4", dicho)

    def test_it_ranks_only_what_was_measured(self):
        """The weakest component named must be one that exists. With growth
        absent, 60 is the floor - not the None that sorted last."""
        dicho = self.decir(tactical_fit=80.0, performance_match=60.0,
                           financial_fit=70.0)
        self.assertIn("strongest on tactical fit (80)", dicho)
        self.assertIn("weakest on performance level (60)", dicho)

    def test_a_full_breakdown_says_nothing_about_absences(self):
        dicho = self.decir(tactical_fit=80.0, performance_match=60.0,
                           financial_fit=70.0, growth_potential=50.0)
        self.assertNotIn("could not be read", dicho)
        self.assertIn("weakest on growth potential (50)", dicho)

    def test_nothing_measured_is_declined_rather_than_scored(self):
        dicho = self.decir()
        self.assertIn("No assessment", dicho)
        self.assertIn("not one component could be read", dicho)

    def test_an_empty_breakdown_is_still_declined(self):
        dicho = self.m.generate_recommendation(
            self.p, self.t, {"overall_score": 70.0, "breakdown": {}})
        self.assertIn("No assessment", dicho)


class TheResponseModelAcceptsWhatTheMatcherProduces(unittest.TestCase):

    def test_a_missing_component_validates(self):
        got = match_schemas.MatchScore(
            overall=70.0, tactical=80.0, performance=None,
            financial=70.0, growth=None,
            weight_assessed=0.55, components_missing=["performance_match",
                                                      "growth_potential"])
        self.assertIsNone(got.performance)
        self.assertEqual(got.components_missing,
                         ["performance_match", "growth_potential"])

    def test_the_overall_is_still_required(self):
        """Not nullable on purpose: six call sites rank and filter on it."""
        with self.assertRaises(Exception):
            match_schemas.MatchScore(overall=None, tactical=80.0,
                                     performance=80.0, financial=80.0,
                                     growth=80.0)

    def test_the_range_is_still_enforced(self):
        with self.assertRaises(Exception):
            match_schemas.MatchScore(overall=70.0, tactical=140.0,
                                     performance=None, financial=None,
                                     growth=None)

    def test_the_share_assessed_is_a_proportion_not_a_percentage(self):
        with self.assertRaises(Exception):
            match_schemas.MatchScore(overall=70.0, weight_assessed=55.0)


if __name__ == "__main__":
    unittest.main(verbosity=2)
