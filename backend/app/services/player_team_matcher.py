import math

import numpy as np
from typing import Dict, List


class Player:
    """Represents a football player with performance metrics"""

    def __init__(self, player_id: str, name: str, age, position: str):
        # age is Optional[int]: None where the source carries no date of
        # birth, which the scoring reads as "not assessed" rather than
        # substituting a number.
        self.id = player_id
        self.name = name
        self.age = age
        self.position = position
        self.metrics = {}
        self.performance_history = []
        self.market_value = 0
        self.performance_index = None
        self.playing_style_vector = None


class Team:
    """Represents a football team with requirements and constraints"""

    def __init__(self, team_id: str, name: str, league: str, budget: float):
        self.id = team_id
        self.name = name
        self.league = league
        self.budget = budget
        self.formation = "4-3-3"
        self.playing_style = {}
        self.position_needs = {}
        self.performance_requirements = {}
        self.expected_index = None

    def set_requirements(self, requirements: Dict):
        """Set team requirements for player matching"""
        self.position_needs = requirements.get("positions", {})
        self.performance_requirements = requirements.get("performance", {})
        self.playing_style = requirements.get("style", {})


class PlayerTeamMatcher:
    """Main matching engine"""

    def __init__(self):
        # Financial fit is now an affordability gate: it reads 1.0 for most
        # realistic moves, so it carries little information and gets less
        # weight. Growth depends only on the player, so it never separates one
        # club from another either. Tactical and performance are what actually
        # discriminate between destinations, so they carry the score.
        self.weights = {
            "tactical_fit": 0.35,
            "performance_match": 0.40,
            "financial_fit": 0.10,
            "potential_growth": 0.15,
        }

    # Positions a player can credibly cover beyond their primary one
    ADJACENT_POSITIONS = {
        "ST": ["CAM", "RW", "LW"], "CAM": ["CM", "ST", "RW", "LW"],
        "RW": ["LW", "ST", "CAM", "RM"], "LW": ["RW", "ST", "CAM", "LM"],
        "CM": ["CAM", "CDM", "RM", "LM"], "CDM": ["CM", "CB"],
        "CB": ["CDM", "RB", "LB"], "RB": ["LB", "CB", "RM"], "LB": ["RB", "CB", "LM"],
    }

    # A squad this thin at a position is a gap whoever is already there.
    HEALTHY_DEPTH = 3

    def _positional_need(self, player: Player, team: Team, org_ids=None) -> tuple:
        """How badly this club needs this position, read from its actual squad.

        Position needs used to come only from a hand-written list of four
        priorities per club. With twenty clubs that is eighty slots for nine
        positions, so whether a player "fits a need" was decided by how the
        list happened to be written — a right winger matched four clubs and
        missed sixteen. Squad membership now answers the question directly:
        a club needs a position when it has few players there, or when the ones
        it has fall short of the level the club operates at. The curated list
        stays as a fallback for clubs with no squad on file.

        Returns (score, basis) so the report can say which one was used.
        """
        # The constructor takes team_id but stores it as .id, so reading
        # "team_id" off the instance always came back None and every lookup
        # fell through to the curated list without the squad ever being read.
        team_id = getattr(team, "id", None) or getattr(team, "team_id", None)
        squad = []
        if team_id:
            try:
                rows = self._query_squad(int(team_id), player.position, org_ids)
                squad = [float(r[0]) for r in rows if r[0] is not None]
            except Exception:  # noqa: BLE001 - fall back to the curated list
                squad = []

        # An empty result means one of two very different things, and treating
        # them alike wasted the strongest signal available: a club with a squad
        # on file and nobody in this position has a hole, which is maximum
        # need — not missing data.
        if not squad and self._squad_size(team_id, org_ids):
            return 1.0, f"no {player.position} in the squad at all"

        if not squad:
            needs = team.position_needs or []
            if player.position in needs:
                return 1.0, "listed as a club priority"
            if any(p in needs for p in self.ADJACENT_POSITIONS.get(player.position, [])):
                return 0.75, "adjacent to a club priority"
            return 0.55, "not among the club's listed priorities"

        # Depth: fewer bodies at the position means more need
        depth_need = max(0.0, min(1.0, (self.HEALTHY_DEPTH - len(squad)) / self.HEALTHY_DEPTH))

        # Quality: how the incumbents compare to the club's expected level
        expected = getattr(team, "expected_index", None) or 70.0
        best_incumbent = max(squad)
        quality_need = max(0.0, min(1.0, (float(expected) - best_incumbent) / 20.0))

        need = 0.45 + (depth_need * 0.30) + (quality_need * 0.25)
        basis = (
            f"{len(squad)} {player.position}(s) in the squad, "
            f"best index {best_incumbent:.1f} vs club level {float(expected):.0f}"
        )
        return round(min(1.0, need), 3), basis

    def _squad_size(self, team_id, org_ids=None) -> int:
        """How many players the club has on file, regardless of position.

        Scoped like every other raw read: a squad count that included another
        client's memberships would turn "this club has nobody here" into a
        false negative, and that flag drives maximum positional need.
        """
        if not team_id or not org_ids:
            return 0
        try:
            from app.db.scoped import scoped_query

            row = scoped_query(
                "SELECT count(*) FROM squad_memberships "
                "WHERE team_id = :t AND left_at IS NULL "
                "AND organization_id IN :org_ids",
                {"t": int(team_id)},
                org_ids,
            )
            return int(row[0][0]) if row else 0
        except Exception:  # noqa: BLE001
            return 0

    def _query_squad(self, team_id: int, position: str, org_ids=None) -> list:
        """Indices of the club's current players in a position."""
        if not org_ids:
            return []
        try:
            from app.db.scoped import scoped_query

            return scoped_query(
                """
                SELECT (p.performance_index->>'value')::float
                FROM squad_memberships m
                JOIN players p ON p.id = m.player_id
                WHERE m.team_id = :team_id AND p.position = :position
                  AND (p.performance_index->>'value') IS NOT NULL
                  AND m.left_at IS NULL
                  AND m.organization_id IN :org_ids
                """,
                {"team_id": int(team_id), "position": position},
                org_ids,
            )
        except Exception:  # noqa: BLE001
            return []

    def calculate_tactical_fit(self, player: Player, team: Team, org_ids=None) -> float:
        """How well the player suits the team's needs and playing style.

        Replaces the previous hardcoded style placeholder: the style component
        now compares the player's actual metrics against the club's declared
        possession / pressing profile.
        """
        position_match, self._last_need_basis = self._positional_need(player, team, org_ids)

        # Evened out from 60/40: the position side leans on curation (or on a
        # squad that may be small), while the style side is measured from match
        # events, so neither should dominate the other.
        style_score = self._calculate_style_score(player, team)
        if style_score is None:
            # Half the component could not be read, so the other half is the
            # whole answer rather than being averaged against a stand-in.
            return position_match
        return position_match * 0.5 + style_score * 0.5

    # What "good" looks like per role, so style fit stops using one yardstick.
    STYLE_REFERENCE = {
        "attack":   {"completion": 0.80, "progressive": 4.0, "actions": 1.5},
        "midfield": {"completion": 0.87, "progressive": 6.0, "actions": 4.0},
        "defense":  {"completion": 0.90, "progressive": 5.0, "actions": 5.0},
    }

    def _calculate_style_score(self, player: Player, team: Team) -> float:
        """Match player output against the club's tactical identity.

        References are per position group: judging a striker's pressing by the
        same tackle count as a midfielder repeated the defensive bias we had
        already removed from performance fit.
        """
        style = team.playing_style or {}
        metrics = player.metrics or {}
        if not style or not metrics:
            return None

        group = self.POSITION_GROUP.get(player.position, "midfield")
        ref = self.STYLE_REFERENCE[group]

        passing = metrics.get("passing", {})
        defensive = metrics.get("defensive", {})
        components = []

        possession = style.get("possession")
        if possession is not None:
            # A weighted mean renormalises exactly over the terms that were
            # measured: with only completion in hand it is completion, not
            # completion against a zero somebody never counted. These read
            # `or 0`, which also swallowed a measured zero.
            terms = [(passing.get("completion_rate"), ref["completion"], 0.6),
                     (passing.get("progressive_passes_per_90"), ref["progressive"], 0.4)]
            measured = [(v, r, w) for v, r, w in terms
                        if isinstance(v, (int, float)) and r > 0]
            if measured:
                weight = sum(w for _, _, w in measured)
                passing_quality = sum(
                    min(float(v) / r, 1.0) * w for v, r, w in measured) / weight
                components.append(passing_quality * possession + (1 - possession) * 0.6)

        pressing = style.get("pressing_intensity")
        if pressing is not None:
            # A sum, not a mean, so it cannot be renormalised: tackles alone
            # do not estimate tackles plus interceptions without assuming
            # what the missing half would have been. Both or neither.
            tackles = defensive.get("tackles_per_90")
            intercepts = defensive.get("interceptions_per_90")
            if isinstance(tackles, (int, float)) and isinstance(intercepts, (int, float)):
                work_rate = min((float(tackles) + float(intercepts)) / ref["actions"], 1.0)
                components.append(work_rate * pressing + (1 - pressing) * 0.6)

        # None, not 0.6: the club declares a style and nothing the player
        # carries speaks to it, which is an absence rather than a middling
        # fit. calculate_tactical_fit leans on the positional need alone.
        return float(np.mean(components)) if components else None

    # Position-aware reference values (per 90) used to normalize performance.
    # Declared curation: elite-ish targets per role, not scraped data.
    POSITION_METRICS = {
        "attack": [
            ("shooting", "goals_per_90", 0.5),
            ("shooting", "assists_per_90", 0.3),
            ("shooting", "shots_per_90", 3.0),
            ("shooting", "xG_per_shot", 0.15),
            ("passing", "key_passes_per_90", 2.0),
        ],
        "midfield": [
            ("passing", "completion_rate", 0.85),
            ("passing", "progressive_passes_per_90", 6.0),
            ("passing", "key_passes_per_90", 1.8),
            ("defensive", "tackles_per_90", 2.5),
            ("defensive", "interceptions_per_90", 2.5),
        ],
        "defense": [
            ("defensive", "tackles_per_90", 3.0),
            ("defensive", "interceptions_per_90", 3.0),
            ("passing", "completion_rate", 0.85),
            ("passing", "progressive_passes_per_90", 4.0),
        ],
    }

    POSITION_GROUP = {
        "ST": "attack", "RW": "attack", "LW": "attack", "CAM": "attack",
        "CM": "midfield", "CDM": "midfield", "RM": "midfield", "LM": "midfield",
        "CB": "defense", "RB": "defense", "LB": "defense", "GK": "defense",
    }

    def calculate_performance_fit(self, player: Player, team: Team) -> float:
        """Score the player's output against role-appropriate expectations.

        Previously this only checked pass completion and defensive actions,
        which structurally penalised attackers (a striker doesn't tackle).
        Now each position group is judged on the metrics that matter for it.
        """
        if not player.metrics:
            return None

        group = self.POSITION_GROUP.get(player.position, "midfield")
        scores = []
        for category, metric, reference in self.POSITION_METRICS[group]:
            value = player.metrics.get(category, {}).get(metric)
            if value is None or reference <= 0:
                continue
            scores.append(min(float(value) / reference, 1.0))

        # Respect explicit team requirements when provided
        reqs = team.performance_requirements or {}
        if "min_pass_completion" in reqs and reqs["min_pass_completion"]:
            cr = player.metrics.get("passing", {}).get("completion_rate")
            if cr is not None:
                scores.append(min(float(cr) / reqs["min_pass_completion"], 1.0))
        if "min_defensive_actions" in reqs and reqs["min_defensive_actions"]:
            d = player.metrics.get("defensive", {})
            t, i = d.get("tackles_per_90"), d.get("interceptions_per_90")
            # Both or neither, for the same reason as the pressing term: a
            # club asking for a number of defensive actions cannot be
            # answered with half of them, and `or 0` answered it with a zero.
            if isinstance(t, (int, float)) and isinstance(i, (int, float)):
                scores.append(
                    min((float(t) + float(i)) / reqs["min_defensive_actions"], 1.0))

        # Two halves, each able to be absent. Returning 0.6 for a role
        # nothing could score, or 0.7 for a level with no index to compare,
        # put a guess into the headline figure at full weight. The halves
        # renormalise over whichever was read, and the component declines
        # only when neither was.
        role_score = float(np.mean(scores)) if scores else None
        level_score = self._calculate_level_fit(player, team)
        halves = [(role_score, 0.6), (level_score, 0.4)]
        measured = [(v, w) for v, w in halves if v is not None]
        if not measured:
            return None
        weight = sum(w for _, w in measured)
        return sum(v * w for v, w in measured) / weight

    def calculate_financial_fit(self, player: Player, team: Team) -> float:
        """Affordability, not cheapness.

        The old formula rewarded low value: the cheaper a player was relative
        to the budget, the closer to 1.0 the score — so a modest player scored
        better financially at a rich club than a star did. Affordability is
        really a gate: everything comfortably affordable scores the same, and
        the score only drops as the fee starts to strain the budget.
        """
        if player.market_value <= 0 or team.budget <= 0:
            # Was 0.7, "neutral, never a bonus" - but a neutral entered the
            # weighted total at full weight all the same, and 0.7 is a good
            # affordability score. Absent, the term leaves the average.
            return None

        share = player.market_value / team.budget

        # Affordability is still a gate — cheapness is never rewarded — but a
        # flat 1.0 for everything comfortably affordable made this component
        # constant across most moves, so it carried no information. Grading the
        # easy range by how much of the budget the fee consumes distinguishes
        # "the club barely notices" from "this is their signing of the year",
        # which is a real difference to a sporting director.
        if share <= 0.05:
            return 1.0                                      # pocket change
        if share <= 0.25:
            return 1.0 - (share - 0.05) * (0.15 / 0.20)     # 1.00 -> 0.85
        if share <= 0.60:
            return 0.85 - (share - 0.25) * (0.25 / 0.35)    # 0.85 -> 0.60
        if share <= 1.0:
            return 0.6 - (share - 0.60) * (0.35 / 0.40)     # 0.60 -> 0.25
        return max(0.1, 0.25 - (share - 1.0) * 0.15)

    def _calculate_level_fit(self, player: Player, team: Team) -> float:
        """Is the player at the level this club operates at?

        Without this the matcher had no notion of standing: every club was
        judged against the same fixed reference values, so a modest player
        scored much the same at an elite club as anywhere else.
        """
        expected = getattr(team, "expected_index", None)
        index_data = getattr(player, "performance_index", None) or {}
        index = index_data.get("value") if isinstance(index_data, dict) else None

        if not expected or not isinstance(index, (int, float)) or index <= 0:
            # No level to compare against, or nothing to compare.
            return None

        ratio = float(index) / float(expected)
        if ratio < 1.0:
            return max(0.0, 1.0 - (1.0 - ratio) * 4.0)
        if ratio <= 1.25:
            return 1.0
        return max(0.5, 1.0 - (ratio - 1.25) * 0.8)

    # DECIDED, not measured. Where development peaks, in index points of gap
    # between the club's expected level and the player's own, and how quickly
    # it falls away either side.
    #
    # PEAK = +6: the squad asks for about six points more than he delivers
    # today - a clear step up he can still hold a place in.
    # WIDTH = 12: at twenty points above him the development value is roughly
    # halved, and at thirty it is marginal, which is the bench.
    #
    # Neither has been validated against completed transfers, because Kumu has
    # no transfer outcomes to validate against. They are judgements declared in
    # advance, in the same sense as league strength and club playing styles,
    # and they get replaced by measurement when outcome data exists.
    DEVELOPMENT_PEAK = 6.0
    DEVELOPMENT_WIDTH = 12.0

    def calculate_growth_potential(self, player: Player, team: Team = None) -> float:
        """How much this player stands to develop AT THIS CLUB.

        This used to take only the player, so the same number repeated across
        every destination and the component never helped choose between clubs.
        Development is a two-sided thing: the player brings age and trajectory,
        the club brings a level to grow into. A rising player has room at a club
        that operates above him and little at one he already outgrows.
        """
        # One source for this index, and it is the pipeline's.
        #
        # It builds the index from rated appearances only and writes nothing
        # at all below three of them - "not enough matches -> absent, not
        # faked", in its own comment. This fell back to recomputing the same
        # quantity from the raw history, where a missing rating counted as 5,
        # a missing pass completion as 0.7, and fewer than five appearances
        # returned a flat {"value": 50, "trend": 0}. Two computations of one
        # number, and only one of them declined; the recomputation has been
        # deleted along with the two other dead methods beside it.
        index_data = getattr(player, "performance_index", None)
        index_data = index_data if isinstance(index_data, dict) else {}
        index = index_data.get("value")
        trend = index_data.get("trend")

        # Trajectory: is he trending up? Held neutral where nobody measured
        # one, the same way the age term below is, rather than read off a
        # slope fitted to default ratings.
        trend_score = (
            max(0.0, min(1.0, 0.5 + float(trend) / 10))
            if isinstance(trend, (int, float)) else None
        )

        # No date of birth in this source, so age is usually None and the
        # component is held neutral rather than pretending to discriminate.
        #
        # The test used to be "not age or age == 26", because the
        # adapters laundered a missing age into 26 before it arrived. Reading
        # a real 26-year-old as unknown is the cost of recognising a sentinel
        # instead of an absence. The adapters now pass None through, so the
        # absence is the thing being tested.
        age = getattr(player, "age", None)
        if not isinstance(age, (int, float)) or isinstance(age, bool):
            age_score = None
        else:
            # Runway left, falling in a straight line between two ages that
            # each mean something a scout can argue with - the same shape the
            # headroom term below settled on, and for the same reason.
            #
            # Three things were wrong with the bands this replaces. They were
            # unbounded above: 1 - (age - 23) / 15 floors at zero but never
            # caps, so a seventeen-year-old scored 1.4 and the growth
            # component came out at 1.16, which multiplied by a hundred is a
            # match percentage above a hundred. They had a cliff: 0.6 the day
            # before a thirtieth birthday and 0.2 the day after, a third of
            # the score gone overnight. And past thirty they were flat, so a
            # thirty-year-old and a thirty-eight-year-old had the same
            # development ahead of them.
            runway = float(self.AGE_RUNWAY_SPENT - self.AGE_RUNWAY_FULL)
            age_score = max(0.0, min(1.0,
                                     (self.AGE_RUNWAY_SPENT - float(age)) / runway))

        # Whatever of the three could be read, with the weights
        # renormalised over them. Age and trajectory each fell back to 0.5,
        # so a player with no birth date and no rated appearances scored
        # exactly 0.5 on development - a figure assembled out of two
        # stand-ins and carried into the headline at full weight.
        def _blend(*terms):
            measured = [(v, w) for v, w in terms if v is not None]
            if not measured:
                return None
            weight = sum(w for _, w in measured)
            return sum(v * w for v, w in measured) / weight

        if team is None:
            return _blend((age_score, 0.4), (trend_score, 0.6))

        # Headroom: how much this club would stretch this player.
        #
        # This was monotonic in the level gap, capped at 1.0 and floored at
        # 0.45, and both ends were wrong about football. The cap said a club
        # thirty index points above the player is the best development
        # environment there is; in reality he does not get on the pitch, and
        # minutes are how a footballer develops. The floor said every club
        # below him is equally pointless, which flattened the component into a
        # near-constant: across ten clubs from the Eredivisie to the Premier
        # League, a top player's growth score spanned 1.2 points, and a 62-index
        # teenager scored exactly 70.0 at all ten because they all hit the cap -
        # the model could not tell Ajax from Manchester City for a player whose
        # whole decision is which of the two to join.
        #
        # Development is not monotonic in the gap. It peaks where the squad
        # demands somewhat more than the player currently delivers and falls
        # away on both sides: nothing to learn below, no minutes above. A
        # Gaussian in the gap says exactly that, with two parameters that each
        # mean something a scout can argue with, and no cliffs or clamping.
        expected = getattr(team, "expected_index", None)
        if not expected:
            # No declared level for this club, so there is no gap to measure.
            # Fall back to what the player alone supports rather than inventing
            # a neutral 0.5 that looks like a reading of the club.
            return _blend((age_score, 0.4), (trend_score, 0.6))

        if not isinstance(index, (int, float)):
            # A measured level for the club, but none for the player, so
            # there is no gap between them to read.
            return _blend((age_score, 0.4), (trend_score, 0.6))

        gap = float(expected) - float(index)
        headroom_score = math.exp(
            -((gap - self.DEVELOPMENT_PEAK) ** 2) / (2 * self.DEVELOPMENT_WIDTH ** 2)
        )

        return _blend((age_score, 0.25), (trend_score, 0.35),
                       (headroom_score, 0.40))

    # Where the development runway begins and ends, in years. At or below
    # FULL a player has all of it; by SPENT a development score has nothing
    # left to measure, whatever he is still worth on the pitch today - this
    # term is about growth ahead, not ability now. Both are declared
    # judgements and are meant to be argued with.
    AGE_RUNWAY_FULL = 23
    AGE_RUNWAY_SPENT = 36

    def calculate_match_score(self, player: Player, team: Team, org_ids=None) -> Dict:
        """Calculate overall match score between player and team"""
        tactical = self.calculate_tactical_fit(player, team, org_ids)
        performance = self.calculate_performance_fit(player, team)
        financial = self.calculate_financial_fit(player, team)
        growth = self.calculate_growth_potential(player, team)

        # Only the components that could be read, with their weights
        # renormalised over themselves.
        #
        # Each used to return a neutral where it had nothing to work from -
        # 0.5, 0.6, 0.7 - and that guess entered the total at full weight.
        # Thirty per cent of a score could be three numbers nobody measured,
        # and the reader saw one percentage with no way to tell which part
        # of it was read and which was assumed.
        #
        # The tactical component is always present: positional need comes
        # from the club's squad rather than from the player's metrics, so
        # the total never loses every term and overall_score stays a number
        # for every caller that ranks or filters on it.
        terms = [
            (tactical, self.weights["tactical_fit"], "tactical_fit"),
            (performance, self.weights["performance_match"], "performance_match"),
            (financial, self.weights["financial_fit"], "financial_fit"),
            (growth, self.weights["potential_growth"], "growth_potential"),
        ]
        measured = [(v, w, n) for v, w, n in terms if v is not None]
        weight = sum(w for _, w, _ in measured)
        overall = (sum(v * w for v, w, _ in measured) / weight) * 100 if weight else 0.0

        return {
            "overall_score": round(overall, 1),
            "breakdown": {
                n: (round(v * 100, 1) if v is not None else None)
                for v, w, n in terms
            },
            # Which share of the score was actually read. A reader comparing
            # two players needs to know one of them was scored on less.
            "weight_assessed": round(weight, 4),
            "components_missing": [n for v, w, n in terms if v is None],
        }

    def calculate_fit_score(self, db, player_id, team_id, org_ids=None) -> Dict:
        """Score a player against a team by id, loading both from the database.

        Three call sites (team_service, analytics_service x2) have always called
        this method, but it did not exist — every call raised AttributeError.
        team_service swallowed it in a try/except and returned nothing;
        analytics_service surfaced it as a 500.

        Both rows are fetched WITH the caller's scope. `org_ids` was already a
        parameter and both lookups ignored it, which made this the shared
        back door behind three endpoints that take a club id straight from
        the request: /analytics/advanced with team_fit_analysis, the same
        with scouting_analysis, and /analytics/predict. A signed-in client
        could name another tenant's club and get fit scores computed against
        its budget, formation, declared requirements and measured style - the
        financial component is a ratio against that budget, so the breakdown
        carries the number out.

        All four call sites already pass org_ids, so get_scoped failing
        closed on a missing scope cannot degrade a legitimate call: it turns
        a caller that forgot into an error instead of a leak.
        """
        from app.db import models  # local import avoids a circular dependency
        from app.db.tenancy import get_scoped

        db_player = get_scoped(db, models.Player, int(player_id), org_ids)
        db_team = get_scoped(db, models.Team, int(team_id), org_ids)
        if not db_player or not db_team:
            return {
                "overall_score": 0.0,
                "breakdown": {},
                "error": "player or team not found",
            }

        player = Player(
            player_id=str(db_player.id),
            name=db_player.name or "",
            age=db_player.age,
            position=db_player.position or "",
        )
        # The report's own fee, estimated where none was declared. 0 is how
        # this class says "none", and affordability declines on it.
        from app.core import markets
        player.market_value = markets.fee_for(db, db_player) or 0.0
        # Metrics may carry None for values the pipeline could not compute,
        # and they travel as None. This flattened them to 0.0 because "the
        # scoring maths needs numbers" - but a zero is a number the scoring
        # believes, and it marked a player down for a metric nobody had
        # measured. The same flattening lived in the matches endpoint; both
        # are gone, and the scorers drop what was not measured instead.
        player.metrics = {
            category: dict(values)
            for category, values in (db_player.metrics or {}).items()
            if isinstance(values, dict)
        }
        player.performance_history = db_player.performance_history or []
        player.performance_index = db_player.performance_index or None

        team = Team(
            team_id=str(db_team.id),
            name=db_team.name or "",
            league=db_team.league or "",
            budget=float(db_team.budget or 0),
        )
        team.formation = db_team.formation or "4-3-3"
        team.playing_style = db_team.playing_style or {}
        requirements = db_team.requirements or {}
        team.position_needs = requirements.get("positions", [])
        team.performance_requirements = requirements.get("performance", {})
        team.expected_index = requirements.get("expected_index")

        return self.calculate_match_score(player, team, org_ids)

    def find_matches(
        self, player: Player, teams: List[Team], min_score: float = 70.0
    ) -> List[Dict]:
        """Find all compatible teams for a player"""
        matches = []

        for team in teams:
            score = self.calculate_match_score(player, team)
            if score["overall_score"] >= min_score:
                matches.append(
                    {
                        "team": team,
                        "score": score,
                        "recommendation": self.generate_recommendation(player, team, score),
                    }
                )

        return sorted(matches, key=lambda x: x["score"]["overall_score"], reverse=True)

    def generate_recommendation(self, player: Player, team: Team, score: Dict) -> str:
        """Summarise the score in words that follow from the score.

        The old version called anything under 75 "Good" and always said
        "shows high compatibility", so a 30 read like a 74. The band now goes
        down to "Poor", and the sentence names the strongest and weakest
        component instead of a fixed phrase.
        """
        overall = score.get("overall_score")
        breakdown = score.get("breakdown") or {}
        if overall is None or not breakdown:
            reason = score.get("error") or "no score breakdown"
            return f"No assessment - {player.name} vs {team.name}: {reason}"

        # Band on the same whole number that is printed, so a 49.95 cannot
        # read "Poor match (50)" when 50 is the bottom of "Weak".
        overall = round(overall)
        if overall >= 85:
            strength = "Excellent"
        elif overall >= 75:
            strength = "Strong"
        elif overall >= 65:
            strength = "Good"
        elif overall >= 50:
            strength = "Weak"
        else:
            strength = "Poor"

        labels = {
            "tactical_fit": "tactical fit",
            "performance_match": "performance level",
            "financial_fit": "financial fit",
            "growth_potential": "growth potential",
        }
        # Only the components that were read. Since 1ae15b6 a component
        # nobody could measure arrives as None instead of a neutral guess,
        # and sorting None against floats raises TypeError - a 500 on
        # /matches/calculate for every player with incomplete data.
        # tests/smoke.py caught it against production, twice.
        measured = [(k, v) for k, v in breakdown.items()
                    if isinstance(v, (int, float)) and not isinstance(v, bool)]
        absent = [labels.get(k, k.replace("_", " "))
                  for k, v in breakdown.items()
                  if not (isinstance(v, (int, float))
                          and not isinstance(v, bool))]
        if not measured:
            return ("No assessment - %s vs %s: not one component could be "
                    "read." % (player.name, team.name))
        # Named, not counted. "Scored on 2 of 4" leaves the reader to guess
        # which two, and the answer changes what the figure means: a fit
        # computed without financial fit is a different claim from one
        # computed without growth.
        tail = ("" if not absent else
                " Scored on %d of %d components: %s could not be read."
                % (len(measured), len(breakdown), ", ".join(sorted(absent))))
        ranked = sorted(measured, key=lambda kv: kv[1], reverse=True)
        best_key, best_val = ranked[0]
        worst_key, worst_val = ranked[-1]
        best = labels.get(best_key, best_key.replace("_", " "))
        worst = labels.get(worst_key, worst_key.replace("_", " "))

        if best_val == worst_val:
            detail = f"all components at {best_val:.0f}"
        else:
            detail = (
                f"strongest on {best} ({best_val:.0f}), "
                f"weakest on {worst} ({worst_val:.0f})"
            )
        return (f"{strength} match ({overall:.0f}) - {player.name} at "
                f"{team.name}: {detail}.{tail}")
