import json

import numpy as np
from datetime import datetime
from typing import Any, Dict, List, Optional, Tuple
from dataclasses import dataclass
from enum import Enum


class PerformanceCategory(Enum):
    ELITE = "Elite"
    EXCELLENT = "Excellent"
    GOOD = "Good"
    AVERAGE = "Average"
    BELOW_AVERAGE = "Below Average"


@dataclass
class StatisticalBenchmark:
    """Benchmarks for different positions and leagues"""

    position: str
    league: str
    percentiles: Dict[str, Dict[int, float]]  # metric -> percentile -> value


def ordinal(n) -> str:
    """1st, 2nd, 3rd, 92nd. The report printed "92th" four times in the PDF,
    twice at display size. English ordinals are irregular in the units digit
    except in the teens, which is the whole rule."""
    try:
        n = int(round(float(n)))
    except (TypeError, ValueError):
        return str(n)
    v = abs(n) % 100
    suffix = "th" if 11 <= v <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(abs(n) % 10, "th")
    return f"{n}{suffix}"


class ScoutingReportGenerator:
    """Generates comprehensive scouting reports with statistical analysis"""

    def __init__(self):
        self.benchmarks = self._load_benchmarks()
        self.report_sections = [
            "executive_summary",
            "statistical_overview",
            "strengths_weaknesses",
            "tactical_analysis",
            "physical_profile",
            "mental_attributes",
            "injury_history",
            "market_analysis",
            "comparison_analysis",
            "risk_assessment",
            "negotiation_strategy",
        ]

    def _seller_anchor(self, player_data: Dict) -> Optional[Dict]:
        """Scale for the fee: the market the player is leaving.

        The `or markets.anchor_for(markets.DEFAULT_MARKET)` that used to end
        this line was the same shortcut as the one in `market_of`, a level
        down: an unknown market became "international", €30M per index 100,
        the World Cup scale. Every A-League player carried it. None is the
        answer when nobody has said what market this is.
        """
        return player_data.get("market_anchor")

    def _buyer_anchor(self, team_data: Dict) -> Optional[Dict]:
        """Scale for what he produces: the market the buyer plays in."""
        from app.core import markets
        if team_data.get("market_anchor"):
            return team_data["market_anchor"]
        return markets.anchor_for(
            markets.market_of(team_data.get("league"), team_data.get("country")))

    def _priced_market(self, player_data: Dict) -> Optional[str]:
        """The market a fee would be expressed in, if there is one."""
        return (self._seller_anchor(player_data) or {}).get("market")

    @staticmethod
    def _anchor_field(anchor: Optional[Dict], field: str, default=None):
        """One named accessor instead of six `.get()` on a maybe-None.

        Each of those six used `markets.DEFAULT_MARKET` as its default,
        which is how an unpriceable player ended up denominated in the
        World Cup market six separate times.
        """
        return (anchor or {}).get(field, default)

    # The index a club can find almost for free. Value is what a player adds
    # ABOVE that, not his absolute level: a squad-filler in the Premier League is
    # still a Premier League player, but he is worth little to a club that can
    # sign another like him cheaply. Declared curation, about one and a half
    # deviations below the typical player at 70.
    REPLACEMENT_INDEX = 55.0

    def _above_replacement(self, index) -> float:
        """Share of the gap between replacement and elite that a player covers."""
        if not isinstance(index, (int, float)):
            return 0.0
        span = 100.0 - self.REPLACEMENT_INDEX
        return max(0.0, min(1.0, (float(index) - self.REPLACEMENT_INDEX) / span))

    def _projected_for(self, player_data: Dict, team_data: Dict) -> Dict:
        """The index adjustment, exposed so the report can state it."""
        from app.core import markets
        index = (player_data.get("performance_index") or {}).get("value")
        return markets.project_index(
            index,
            self._anchor_field(self._seller_anchor(player_data), "market"),
            self._anchor_field(self._buyer_anchor(team_data), "market"),
        )

    # What `_market_value` falls back on when there is no index to price from.
    # Named rather than written as a bare 50, because a literal in the middle
    # of a formula reads like a measurement and this one is a stand-in.
    ASSUMED_INDEX = 50

    def _market_value(self, player_data: Dict) -> Optional[float]:
        """The fee to reason about. Estimated from the index when the client
        supplies none, and flagged as an estimate wherever it is shown."""
        value = player_data.get("market_value")
        if isinstance(value, (int, float)) and value > 0:
            return float(value)
        # Only reached through a caller that checked `_can_price`; the sections
        # that would publish this figure refuse to run without one.
        index = (player_data.get("performance_index") or {}).get("value") or self.ASSUMED_INDEX
        anchor = self._anchor_field(self._seller_anchor(player_data), "value")
        if anchor is None:
            # None, not a raise and not a substituted market. An index can
            # only become money through an anchor, and inventing one is how
            # the A-League came to be priced on the World Cup scale. The
            # first draft of this raised instead, which turned an absence
            # into a crash - the same mistake as inventing a figure, just
            # louder.
            return None
        from app.core import markets
        return markets.fee_from_index(index, anchor)

    def _has_market_value(self, player_data: Dict) -> bool:
        value = player_data.get("market_value")
        return isinstance(value, (int, float)) and value > 0

    def _age(self, player_data: Dict) -> Optional[int]:
        """The player's age, or None when the source carries none.

        Only called behind a _has_age guard - every use below does
        arithmetic on it and checks that first. It no longer substitutes a
        stand-in 26 for an absent age: that silently gave a player an age
        nobody had recorded, and a caller that forgot to guard would inherit
        the lie. None makes the absence loud at the first comparison instead.
        """
        value = player_data.get("age")
        return int(value) if isinstance(value, (int, float)) else None

    def _has_age(self, player_data: Dict) -> bool:
        return isinstance(player_data.get("age"), (int, float))

    def _has_budget(self, team_data: Dict) -> bool:
        """Whether this club's means are known.

        A club loaded from a match feed has no budget: the feed records
        what happened on the pitch, not what the club can pay. Eight
        A-League clubs arrived that way and every report against them
        returned 500, because a wage was computed by dividing None by two
        hundred million.
        """
        budget = team_data.get("budget")
        return isinstance(budget, (int, float)) and budget > 0

    def _has_index(self, player_data: Dict) -> bool:
        """Whether this player has a performance index at all.

        `scoring.raw_index` returns None on purpose below three appearances -
        two matches are no trend, and inventing one is the filled-in number
        these reports exist to avoid. So absence here is a state the system
        produces deliberately, and every consumer has to expect it.
        """
        index = (player_data.get("performance_index") or {}).get("value")
        return isinstance(index, (int, float))

    def _index_value(self, player_data: Dict, key: str):
        """One field of the performance index, or None when there is none.

        Five places subscripted `player_data["performance_index"][...]`
        directly. Each took the whole report down with a TypeError on a
        player the system had deliberately left without an index, and each
        was found only by walking into it: fixing one revealed the next.
        They go through here now so absence is a value to handle rather than
        an exception to meet.
        """
        index = player_data.get("performance_index") or {}
        value = index.get(key)
        return value if isinstance(value, (int, float)) else None

    def _can_price(self, player_data: Dict) -> bool:
        """Whether a fee can be reasoned about at all.

        Either the client supplied a price, or there is an index to derive one
        from. With neither, `_market_value` falls back on ASSUMED_INDEX and
        returns a figure built on nothing - and that figure goes on to set the
        buyout clause, the wage and the opening offer. Same fault the age
        substitution had: harmless in an accessor, a published judgement by the
        time it reaches the page.
        """
        # A supplied price needs no market: it is already in euros. An index
        # needs one, because turning an index into money is exactly what the
        # anchor does, and without it the figure would be denominated in a
        # market nobody named.
        if self._has_market_value(player_data):
            return True
        return bool(self._has_index(player_data)
                    and self._seller_anchor(player_data))

    def _query_db(self, sql: str, params: dict, org_ids=None) -> list:
        """Run a read-only query restricted to the caller's tenants.

        `org_ids` is required in practice: peers, comparables and league
        percentiles all feed numbers the client is shown, so reading beyond
        their scope would not merely reveal other clients' players — it would
        compute the wrong figures. Passing nothing returns [] rather than
        silently widening.
        """
        if not org_ids:
            return []
        try:
            from app.db.scoped import scoped_query

            return scoped_query(sql, params, org_ids)
        except Exception:
            return []

    def _load_benchmarks_from_db(self) -> Dict:
        """Fetch pipeline-produced benchmarks from the benchmarks table.

        Returns {} if the table doesn't exist or is empty, so callers can
        fall back to the hardcoded sample without crashing.
        """
        try:
            from sqlalchemy import text
            from app.db.database import SessionLocal

            session = SessionLocal()
            try:
                rows = session.execute(
                    text("SELECT data FROM benchmarks ORDER BY created_at DESC")
                ).fetchall()
            finally:
                session.close()

            merged: Dict = {}
            for (data,) in rows:
                if isinstance(data, dict):
                    for pos, leagues in data.items():
                        for league, metrics in leagues.items():
                            # JSON stores dict keys as strings; percentile keys
                            # must be ints for numeric comparison downstream.
                            fixed = {
                                metric: {int(k): float(v) for k, v in pcts.items()}
                                for metric, pcts in metrics.items()
                            }
                            merged.setdefault(pos, {})[league] = fixed
            return merged
        except Exception:
            return {}

    def _load_benchmarks(self) -> Dict:
        """Load statistical benchmarks: DB first (pipeline-produced), hardcoded fallback."""
        db_benchmarks = self._load_benchmarks_from_db()
        if db_benchmarks:
            return db_benchmarks
        # Fallback: sample benchmarks (used only if the benchmarks table is absent)
        return {
            "CAM": {
                "Premier League": {
                    "pass_completion": {10: 0.72, 25: 0.78, 50: 0.82, 75: 0.86, 90: 0.89},
                    "key_passes_per_90": {10: 0.8, 25: 1.2, 50: 1.8, 75: 2.5, 90: 3.2},
                    "progressive_passes_per_90": {10: 2.0, 25: 3.0, 50: 4.2, 75: 5.5, 90: 7.0},
                    "shots_per_90": {10: 0.8, 25: 1.3, 50: 2.0, 75: 2.8, 90: 3.5},
                    "goals_per_90": {10: 0.05, 25: 0.10, 50: 0.18, 75: 0.28, 90: 0.40},
                    "assists_per_90": {10: 0.05, 25: 0.12, 50: 0.20, 75: 0.32, 90: 0.45},
                }
            },
            "CB": {
                "Premier League": {
                    "pass_completion": {10: 0.78, 25: 0.82, 50: 0.86, 75: 0.89, 90: 0.92},
                    "tackles_per_90": {10: 1.0, 25: 1.8, 50: 2.5, 75: 3.2, 90: 4.0},
                    "interceptions_per_90": {10: 1.5, 25: 2.5, 50: 3.5, 75: 4.5, 90: 5.5},
                    "aerial_duels_won": {10: 0.45, 25: 0.55, 50: 0.65, 75: 0.72, 90: 0.80},
                    "clearances_per_90": {10: 2.0, 25: 3.0, 50: 4.0, 75: 5.0, 90: 6.5},
                    "blocks_per_90": {10: 0.3, 25: 0.6, 50: 0.9, 75: 1.3, 90: 1.8},
                }
            },
        }

    def percentile_population(self, position: str, league: str) -> Optional[str]:
        """The reference population a percentile for this position comes from.

        The club's own league when Kumü holds benchmarks for it, otherwise
        whichever population it does hold. The substitution is legitimate -
        a forward measured against the 2022 World Cup is a real measurement -
        but it has to be named, because until it was the report printed the
        result under the assessing club's league and the reader had no way
        to tell the two apart.
        """
        populations = self.benchmarks.get(position) or {}
        if not populations:
            return None
        if league in populations:
            return league
        # Deterministic: `list(...)[0]` followed whatever order the rows came
        # back in, so the same player could be ranked against a different
        # population on two consecutive loads.
        return sorted(populations)[0]

    def calculate_percentile(self, value: float, metric: str, position: str,
                             league: str) -> Optional[int]:
        """Where `value` sits in that population, or None if there is none.

        It used to return 50 whenever a benchmark was missing. Fifty is not a
        neutral default: it is the assertion that the player is exactly
        average, and it reached the report as "50th percentile · Average
        performance" for metrics Kumü held no reference for at all. Averaged
        together, those defaults became the executive summary's "individual
        metrics (50th)" - a finding about a footballer assembled entirely
        out of his absence.

        None says the honest thing, and every caller now has to decide what
        to show instead of a number.
        """
        population = self.percentile_population(position, league)
        if population is None:
            return None

        benchmarks = self.benchmarks[position][population].get(metric, {})
        if not benchmarks:
            return None

        # Thresholds rise with the percentile, so scanning from the top
        # returns the highest one the value clears. That is right while the
        # thresholds are distinct, and flattery the moment they tie - and
        # they tie at zero, for every metric most players in a position never
        # record. A centre-back with no assists cleared a 90th-percentile
        # threshold of 0.0 and was reported "Assists Per 90: Elite (90th
        # percentile)". A striker with no assists came out "Excellent
        # (75th)". Both figures were measured; both ranks were an artefact
        # of the ties underneath them.
        alcanzados = [p for p in benchmarks if value >= benchmarks[p]]
        if not alcanzados:
            return 10  # below every threshold Kumü holds

        tope = max(alcanzados)
        umbral = benchmarks[tope]
        if value > umbral:
            # Strictly above every threshold it meets, ties included. A
            # centre-back with any assists at all clears a band of five
            # zeroes and is above all of them, which is a rank and a real
            # one: at least nine centre-backs in ten recorded none.
            return tope

        # Sitting exactly on the threshold. Alone, that is an ordinary
        # reading. Shared with lower percentiles, it is a mass point: the
        # value is somewhere inside the band and nothing says where.
        empatados = [p for p in alcanzados if benchmarks[p] == umbral]
        if len(empatados) > 1 and min(empatados) == min(benchmarks):
            # The band reaches the bottom of the table, so there is nothing
            # to report. Reporting its top is the error this guard exists
            # for; reporting its bottom is the same error aimed the other
            # way. Twenty-six of Kumü's tables are in this state, all of
            # them a metric most of a position never records in three
            # matches: goals and assists for defenders, tackles and
            # interceptions for strikers.
            return None
        return min(empatados)

    def categorize_performance(self, percentile: int) -> PerformanceCategory:
        """Categorize performance based on percentile"""
        if percentile >= 90:
            return PerformanceCategory.ELITE
        elif percentile >= 75:
            return PerformanceCategory.EXCELLENT
        elif percentile >= 50:
            return PerformanceCategory.GOOD
        elif percentile >= 25:
            return PerformanceCategory.AVERAGE
        else:
            return PerformanceCategory.BELOW_AVERAGE

    MIN_PEERS_FOR_PERCENTILE = 5

    def _position_peer_metrics(self, position: str, org_ids=None) -> List[Dict]:
        """Every same-position peer's metric block, fetched once per report.

        Percentiles need a population. Absolute thresholds - "completion
        rate above 0.82 is good" - do not have one, and that is how the
        tactical section came to hand out the same verdict to everybody.
        """
        if not position:
            return []
        rows = self._query_db(
            """
            SELECT metrics FROM players
            WHERE position = :position AND metrics IS NOT NULL
              AND organization_id IN :org_ids
            """,
            {"position": position},
            org_ids,
        )
        peers = []
        for row in rows:
            block = row[0]
            if isinstance(block, str):
                try:
                    block = json.loads(block)
                except ValueError:
                    continue
            if isinstance(block, dict):
                peers.append(block)
        return peers

    def _metric_percentile(self, value, path, peers: List[Dict]) -> Optional[float]:
        """Where `value` sits among same-position peers on one metric.

        Returns None rather than a number when the peer group is too small
        to rank against: a percentile computed from three players is not a
        percentile, it is a rumour.
        """
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            return None
        category, metric = path
        values = []
        for block in peers:
            v = (block.get(category) or {}).get(metric)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                values.append(float(v))
        if len(values) < self.MIN_PEERS_FOR_PERCENTILE:
            return None
        below = sum(1 for v in values if v < float(value))
        return round(below / len(values) * 100, 1)

    def _index_peers(self, position: str, org_ids=None, cache=None) -> List[float]:
        """Every same-position index the caller may read, fetched once.

        Two sections want exactly this list - the executive percentile and
        the squad comparison - and each issued the identical statement, so
        one report crossed the continent twice for an answer it already
        held. Measured from Santiago that was 0.47 s of the 4.25 s; on the
        server beside the database it is cheap and still pointless.

        The cache is created per report and passed down rather than kept on
        the instance. `report_generator` is a module-level singleton shared
        by every request, so a cache living on it would hand one tenant's
        peers to the next and would go stale the moment anybody ingested.
        """
        clave = (position, tuple(sorted(org_ids or ())))
        if cache is not None and clave in cache:
            return cache[clave]

        rows = self._query_db(
            """
            SELECT (performance_index->>'value')::float AS v
            FROM players
            WHERE position = :position AND (performance_index->>'value') IS NOT NULL
              AND organization_id IN :org_ids
            """,
            {"position": position},
            org_ids,
        )
        values = [float(r[0]) for r in rows if r[0] is not None]
        if cache is not None:
            cache[clave] = values
        return values

    def _positional_percentile(self, player_data: Dict, org_ids=None,
                               cache=None) -> Optional[Tuple[float, int]]:
        """The player's index among same-position peers, and how many there were.

        The size travels with the figure because the report has to state it.
        A percentile is a claim about a population, and a reader who is not
        told which one will supply one themselves: the executive summary said
        "70th percentile for their position in Bundesliga" for an A-League
        forward, purely because Borussia Dortmund was the club in the
        dropdown. The ranking below has no league filter at all - it is every
        same-position player in the organisations this caller may read.
        """
        position = player_data.get("position") or ""
        index = (player_data.get("performance_index") or {}).get("value")
        if not position or not isinstance(index, (int, float)):
            return None

        values = self._index_peers(position, org_ids, cache)
        if len(values) < 5:
            return None
        rank = round(sum(1 for v in values if v < float(index)) / len(values) * 100, 1)
        return rank, len(values)

    def generate_executive_summary(self, player_data: Dict, team_data: Dict,
                                   org_ids=None, cache=None) -> Dict:
        """Generate executive summary with key findings"""
        unrateable = self.goalkeeping_basis(player_data)
        if unrateable:
            return self._no_executive_summary(player_data, team_data, unrateable)

        match_score = player_data.get("match_score")

        # A verdict needs a score. Where none was supplied the report says so
        # instead of ranking a default against the thresholds below.
        if not isinstance(match_score, (int, float)):
            match_score = None
            recommendation = None
            action = None
        elif match_score >= 85:
            recommendation = "STRONGLY RECOMMENDED"
            action = "Proceed immediately with negotiations"
        elif match_score >= 75:
            recommendation = "RECOMMENDED"
            action = "Proceed with negotiations"
        elif match_score >= 65:
            recommendation = "CONDITIONALLY RECOMMENDED"
            action = "Proceed with caution, address concerns"
        else:
            recommendation = "NOT RECOMMENDED"
            action = "Consider alternative targets"

        # Calculate key metrics. `calculate_percentile` returns None where
        # Kumü holds no reference population, and those are dropped rather
        # than averaged: a missing benchmark used to arrive here as 50 and
        # pull the average toward a verdict nobody measured.
        # Stand-ins are excluded here for the same reason they are excluded
        # from the section below: averaging them produced a figure about
        # Kumü's constants rather than about the player. Two players with
        # nothing in common both reported "individual metrics (51st)".
        rellenos_exec = player_data.get("metrics_filled") or {}
        percentile_values = [
            p for p in (
                self.calculate_percentile(
                    player_data["metrics"].get(cat, {}).get(metric, 0),
                    metric,
                    player_data["position"],
                    team_data["league"],
                )
                for cat in player_data["metrics"]
                for metric in player_data["metrics"][cat]
                if metric not in set(rellenos_exec.get(cat) or ())
            )
            if p is not None
        ]
        # C2: averaging percentiles does not yield a percentile — they are not
        # additive, so a player at p90 and p50 is not "at p70". Rank the player
        # against same-position peers for a real figure, and keep the metric
        # average as a separate, clearly named one.
        metric_percentile_average = (
            float(np.mean(percentile_values)) if percentile_values else None
        )
        ranked = self._positional_percentile(player_data, org_ids, cache)
        peers = ranked[1] if ranked is not None else None
        population = self.percentile_population(
            player_data["position"], team_data["league"])

        if ranked is not None:
            performance_percentile = ranked[0]
        elif metric_percentile_average is not None:
            performance_percentile = metric_percentile_average
        else:
            performance_percentile = None

        # Only a real rank can cap. The average of metric percentiles that
        # stands in when there are too few peers is not a place among players.
        recommendation, action, verdict_basis = self._cap_verdict(
            recommendation, action, ranked[0] if ranked is not None else None)

        return {
            "recommendation": recommendation,
            "action": action,
            "verdict_basis": verdict_basis,
            "match_score": match_score,
            "overall_percentile": (
                # Rounded, as the comparison section rounds the same rank.
                # Truncated here and rounded there, one player was in the 8th
                # percentile on the first page and the 9th on the second.
                int(round(performance_percentile))
                if performance_percentile is not None else None
            ),
            "metric_percentile_average": (
                int(metric_percentile_average)
                if metric_percentile_average is not None else None
            ),
            "percentile_basis": (
                "ranked against the %d same-position players Kumü holds" % peers
                if ranked is not None
                else "average of %d individual metric percentiles, measured "
                     "against %s (no peer ranking available)"
                     % (len(percentile_values), population)
                if metric_percentile_average is not None
                else "not established: no peer ranking and no reference "
                     "population for this position"
            ),
            # Findings say something the headline figures do not. The
            # percentile and the compatibility score already lead the report,
            # and repeating them here made a reader check whether two numbers
            # that looked alike actually were. Each one also carries its
            # origin, so the legend at the top means something.
            "key_findings": self._key_findings(
                player_data, team_data, metric_percentile_average, performance_percentile
            ),
            "executive_statement": self._executive_statement(
                player_data, team_data, recommendation,
                performance_percentile, peers, population,
            ),
            "basis": (
                None if recommendation else
                "No fit score was supplied for this player against this club, "
                "so no recommendation is made. The percentiles below are "
                "unaffected: they rank the player, not the match."
            ),
            # What the figure above rests on, where it rests on less than
            # all of it. Silent at full coverage: a caveat that is always
            # there is decoration, and a reader learns to skip it.
            "match_basis": self._match_basis(player_data),
        }

    # Below this rank in his position a player is recommended at most with
    # conditions, whatever the fit. Declared, like the fit thresholds above:
    # a judgement about what a recommendation may claim, not a measurement.
    VERDICT_RANK_FLOOR = 25

    def _cap_verdict(self, recommendation: Optional[str], action: Optional[str],
                     rank: Optional[float]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Hold back a verdict the player's own level contradicts.

        The verdict was read off the fit alone, and fit is about the club: a
        needed position, a formation that uses it, a fee it can pay. A
        centre-back in the 10th percentile, 16.9% below a typical one, came
        out "RECOMMENDED - Proceed with negotiations" on the page that then
        called him a lateral move. Fit can make a poor player suitable; it
        cannot make him good, so it no longer gets to recommend him alone.

        Compared on the rounded rank, which is the figure on the page. A cap
        triggered at 24.6 under a printed "25th" would look like a mistake.
        """
        if (recommendation not in ("RECOMMENDED", "STRONGLY RECOMMENDED")
                or rank is None or round(rank) >= self.VERDICT_RANK_FLOOR):
            return recommendation, action, None
        return (
            "CONDITIONALLY RECOMMENDED",
            "Proceed with caution, address concerns",
            "The fit alone would read %s. It is held at conditional because "
            "he ranks in the %s percentile for his position, and Kumü "
            "recommends nobody outright from below the %s."
            % (recommendation.lower(), ordinal(round(rank)),
               ordinal(self.VERDICT_RANK_FLOOR)),
        )

    # The four components of a match score, named for a reader rather than
    # for the dictionary they arrive in.
    _NOMBRE_COMPONENTE = {
        "tactical_fit": "tactical fit",
        "performance_match": "performance",
        "financial_fit": "affordability",
        "growth_potential": "development",
    }

    def _match_basis(self, player_data: Dict) -> Optional[str]:
        """How much of the match score was read, when it was not all of it.

        The matcher drops a component it cannot measure and renormalises the
        weights over the rest, which keeps a guess out of the figure but
        leaves two players looking comparable when one was scored on half as
        much. This says which half is missing.
        """
        peso = player_data.get("match_weight_assessed")
        faltan = player_data.get("match_components_missing") or []
        if not isinstance(peso, (int, float)) or peso >= 1 or not faltan:
            return None
        nombres = [self._NOMBRE_COMPONENTE.get(n, n.replace("_", " ")) for n in faltan]
        if len(nombres) == 1:
            lista = nombres[0]
        else:
            lista = ", ".join(nombres[:-1]) + " and " + nombres[-1]
        return (
            "Measured on %d%% of what makes up this figure: nothing here "
            "could score %s, so %s left the average rather than entering it "
            "as a guess."
            % (round(peso * 100), lista, "they" if len(nombres) > 1 else "it")
        )

    def _executive_statement(self, player_data: Dict, team_data: Dict,
                             recommendation: str, percentile: Optional[float],
                             peers: Optional[int],
                             population: Optional[str]) -> str:
        """The headline sentence, naming the population the figure came from.

        It used to end "…percentile for their position in {league}", where
        the league was the assessing club's. K. Jelacic, an A-League forward,
        was reported at the 70th percentile "in Bundesliga" because Borussia
        Dortmund happened to be selected. The percentile was sound; the
        population was invented by the sentence that reported it, and a
        reader checking the claim against the Bundesliga would have found
        nothing to check it against.
        """
        # recommendation is None where no fit score reached this report.
        # This read recommendation.lower() unconditionally, which was safe
        # only while a placeholder guaranteed a verdict.
        opening = (
            "%s represents a %s acquisition for %s."
            % (player_data["name"], recommendation.lower(), team_data["name"])
            if recommendation else
            "%s is not scored against %s, so no recommendation is made."
            % (player_data["name"], team_data["name"])
        )

        if peers:
            return ("%s Statistical analysis places the player in the %s "
                    "percentile among the %d same-position players Kumü "
                    "holds." % (opening, ordinal(percentile), peers))

        if percentile is not None:
            return ("%s No peer ranking was available, so the %s percentile "
                    "shown is an average of this player's individual metrics "
                    "against %s, not a rank among other players."
                    % (opening, ordinal(percentile), population))

        return ("%s No percentile is stated: Kumü holds neither a peer group "
                "for this position nor a reference population to measure the "
                "individual metrics against." % opening)

    def _no_executive_summary(self, player_data: Dict, team_data: Dict,
                              reason: str) -> Dict:
        """The headline when there is nothing to recommend from.

        `recommendation` is read off `match_score`. That used to be set to a
        placeholder 75.0 by `generate_full_report` when the caller supplied
        none, and for a goalkeeper nobody could rate it came out of the
        report as RECOMMENDED and "proceed with negotiations" - a transfer
        verdict assembled from a default. The percentiles below it were no
        better: they averaged outfield metrics for a player who is not judged
        on any of them. The placeholder is gone; an unscored player now
        reaches the executive summary with None and is told so.
        """
        return {
            "recommendation": None,
            "action": None,
            "match_score": None,
            "overall_percentile": None,
            "metric_percentile_average": None,
            "percentile_basis": reason,
            "key_findings": [{"text": reason, "origin": "decided"}],
            "executive_statement": (
                f"{player_data['name']} is not assessed for "
                f"{team_data['name']}. {reason}"
            ),
            "basis": reason,
        }

    def _key_findings(self, player_data: Dict, team_data: Dict,
                      metric_avg: float, overall: float) -> list:
        """Findings as text plus provenance, never as a bare assertion.

        Each entry is {"text", "origin"}, where origin is measured, estimated
        or decided. The interface marks them accordingly; anything that only
        renders the string still reads correctly.
        """
        out = []

        # Where the player is strong and weak relative to his own average, which
        # is more useful than a single overall rank the header already shows.
        #
        # Both figures can now be absent: the metric average is None when no
        # benchmark covers this position, the overall rank when there is also
        # no peer group. Comparing them was how a pair of missing populations
        # used to become "rates higher overall than the individual metrics
        # suggest" - a contrast drawn between two numbers that were both the
        # same default.
        comparable = (
            isinstance(metric_avg, (int, float))
            and isinstance(overall, (int, float))
        )
        if comparable and abs(metric_avg - overall) >= 8:
            if metric_avg > overall:
                out.append({
                    "text": (f"Individual metrics ({ordinal(metric_avg)}) rate higher than "
                             f"the overall rank ({ordinal(overall)}): strong in parts, "
                             f"less so as a whole"),
                    "origin": "measured",
                })
            else:
                out.append({
                    "text": (f"Rates higher overall ({ordinal(overall)}) than the "
                             f"individual metrics ({ordinal(metric_avg)}) suggest"),
                    "origin": "measured",
                })

        historial = player_data.get("performance_history") or []
        if historial:
            out.append({
                "text": f"Assessed on {len(historial)} appearances"
                        + ("" if len(historial) >= 5
                           else " — a short log; read the trend loosely"),
                "origin": "measured",
            })

        # Whether an age was recorded, and nothing else.
        #
        # This also rejected an age equal to the pipeline's old stand-in 26, because the pipeline
        # wrote 26 into the column for every player and a filled-in 26 could
        # not be told from a real one. The pipeline writes NULL now
        # (ESTIMATED_AGE is None in load.py) and the column agrees: 351 rows
        # carry no age at all and 26 is not among the values that appear. So
        # the guard had stopped protecting anyone, and had started lying to
        # the few players who really are 26 - telling them their age was not
        # carried while it sat in their row.
        #
        # The test lives in _has_age alone, which is where the physical
        # profile already asks it. Two copies of one condition is how this
        # drifted.
        edad_declarada = self._has_age(player_data)
        if edad_declarada:
            edad = self._age(player_data)
            out.append({
                "text": f"Age {edad}"
                        + (", at the centre of a typical career peak"
                           if 23 <= edad <= 28 else ", outside the usual peak window"),
                "origin": "measured",
            })
        else:
            # Never dressed up as a strength: the source carries no birth date,
            # so an age here would be Kumü's assumption wearing a tick mark.
            out.append({
                "text": "Age is not carried by this data source, so no "
                        "age-dependent judgement is made",
                "origin": "decided",
            })

        presupuesto = (team_data.get("budget") or 0)
        valor = self._market_value(player_data)
        # This finding reads the fee without asking whether there is one -
        # the only money in the report that `generate_market_analysis`'s
        # guard does not cover, because it is produced here.
        if presupuesto and valor is not None:
            share = valor / presupuesto
            if share <= 0.4:
                veredicto = "comfortably within budget"
            elif share <= 0.8:
                veredicto = "a significant share of the budget"
            else:
                veredicto = "beyond what this budget absorbs"
            out.append({
                "text": f"At {self._fmt_money(valor)}, {veredicto} "
                        f"({self._fmt_share(share)} of {self._fmt_money(presupuesto)})",
                # The public population carries a value because market.py derived
                # it from the index, so "the field is populated" does not mean
                # "somebody observed this price". Only a client-supplied figure
                # is a measurement.
                "origin": ("measured"
                           if (self._has_market_value(player_data)
                               and self._declared_price(player_data))
                           else "estimated"),
            })

        return out

    @staticmethod
    def _listar(items: List[str]) -> str:
        """"a", "a and b", "a, b and c" - so a sentence naming what is
        missing reads as a sentence."""
        items = list(items)
        if len(items) <= 1:
            return items[0] if items else ""
        return "%s and %s" % (", ".join(items[:-1]), items[-1])

    @staticmethod
    def _fmt_share(share: float) -> str:
        """A share of a budget, rounded rather than truncated.

        `int(share * 100)` cut the decimals off, so €822K against a €110M
        budget printed "0% of €110.0M" - a fee the club is certainly paying,
        reported as costing nothing - and it cut the other way too, printing
        99% for 99.6%. Under one per cent is said in words, because "1%" for
        0.7% is its own small lie and the reader only needs to know the fee
        barely registers.
        """
        pct = (share or 0.0) * 100
        if pct <= 0:
            return "0%"
        if pct < 1:
            return "under 1%"
        return "%d%%" % round(pct)

    @staticmethod
    def _fmt_money(v) -> str:
        if not isinstance(v, (int, float)) or v <= 0:
            return "—"
        return f"€{v/1e6:.1f}M" if v >= 1e6 else f"€{v/1e3:.0f}K"

    def generate_statistical_overview(self, player_data: Dict, team_data: Dict) -> Dict:
        """Generate detailed statistical analysis"""
        position = player_data["position"]
        league = team_data["league"]
        metrics_analysis = {}

        population = self.percentile_population(position, league)
        # A metric the source did not carry is not scored at all. It used to
        # be: `merge_metrics` supplied a stand-in, the stand-in was measured
        # against the positional benchmark like any other figure, and
        # anything it scored at or above the 75th arrived on the page under
        # "Statistical Strengths". A pass difficulty score of 0.6 - Kumü's
        # constant, carried by no source in the database - is above the 90th
        # for every position, so every player Kumü holds was published as
        # elite at it. 1.5 interceptions is elite for a striker, good for a
        # centre-back and average for a winger: one constant, three verdicts,
        # none of them about a footballer.
        rellenos = player_data.get("metrics_filled") or {}
        sin_medir = []

        for category, metrics in player_data["metrics"].items():
            rellenos_cat = set(rellenos.get(category) or ())
            category_analysis = {}
            for metric, value in metrics.items():
                if metric in rellenos_cat:
                    sin_medir.append(metric.replace("_", " "))
                    continue
                percentile = self.calculate_percentile(value, metric, position, league)
                # A metric Kumü holds no benchmark for keeps its value and
                # loses its verdict. It used to keep both: `calculate_percentile`
                # answered 50 and `categorize_performance(50)` turned that into
                # "Average performance", so a figure nobody had anything to
                # compare against was reported as unremarkable.
                category_analysis[metric] = {
                    "value": value,
                    "percentile": percentile,
                    "performance": (
                        self.categorize_performance(percentile).value
                        if percentile is not None else None
                    ),
                    "vs_league_average": self._compare_to_average(value, metric, position, league),
                }
            metrics_analysis[category] = category_analysis

        return {
            "position_specific_analysis": metrics_analysis,
            # Named, because a metric that is simply absent from the list
            # above reads as one Kumü chose not to show.
            "metrics_basis": (
                "Not scored: this source carries no %s for this player, so "
                "Kumü's working stand-ins are left out of the ranking rather "
                "than ranked." % self._listar(sorted(set(sin_medir)))
                if sin_medir else None
            ),
            # Named once for the whole section, so every percentile under it
            # is read against the population that actually produced it rather
            # than against the club the reader happens to be assessing for.
            "percentile_population": population,
            "percentile_basis": (
                "Percentiles are measured against %s." % population
                if population else
                "No percentiles: Kumü holds no reference population for this "
                "position."
            ),
            "statistical_strengths": self._identify_statistical_strengths(metrics_analysis),
            "statistical_weaknesses": self._identify_statistical_weaknesses(metrics_analysis),
            "consistency_rating": self._calculate_consistency(
                player_data.get("performance_history", [])
            ),
            "form_trajectory": self._analyze_form_trajectory(
                player_data.get("performance_history", [])
            ),
        }

    def _compare_to_average(self, value: float, metric: str, position: str, league: str) -> str:
        """Compare value to the reference population's median.

        Shares `percentile_population` with the percentiles above so the two
        cannot disagree about which population they mean - and so the
        substitution is made in one place, deterministically, instead of by
        whichever key `list(...)` happened to yield first.
        """
        population = self.percentile_population(position, league)
        if population is None:
            return "No benchmark available"

        avg_value = self.benchmarks[position][population].get(metric, {}).get(50, 0)
        if avg_value == 0:
            return "No benchmark available"

        percentage_diff = ((value - avg_value) / avg_value) * 100

        if percentage_diff > 20:
            return f"+{percentage_diff:.1f}% well above average"
        elif percentage_diff > 0:
            return f"+{percentage_diff:.1f}% above average"
        elif percentage_diff > -20:
            return f"{percentage_diff:.1f}% below average"
        else:
            return f"{percentage_diff:.1f}% well below average"

    def _identify_statistical_strengths(self, metrics_analysis: Dict) -> List[str]:
        """Identify player's statistical strengths"""
        strengths = []
        for category, metrics in metrics_analysis.items():
            for metric, analysis in metrics.items():
                if analysis["percentile"] is None:
                    continue
                if analysis["percentile"] >= 75:
                    strengths.append(
                        f"{metric.replace('_', ' ').title()}: {analysis['performance']} ({analysis['percentile']}th percentile)"
                    )
        return strengths[:5]  # Top 5 strengths

    def _identify_statistical_weaknesses(self, metrics_analysis: Dict) -> List[str]:
        """Identify player's statistical weaknesses"""
        weaknesses = []
        for category, metrics in metrics_analysis.items():
            for metric, analysis in metrics.items():
                # An unbenchmarked metric is not a weakness. With the old
                # default of 50 it never reached this line; with None it
                # would have raised, which is the better failure but still
                # not the right answer.
                if analysis["percentile"] is None:
                    continue
                if analysis["percentile"] < 40:
                    weaknesses.append(
                        f"{metric.replace('_', ' ').title()}: {analysis['performance']} ({analysis['percentile']}th percentile)"
                    )
        return weaknesses[:3]  # Top 3 weaknesses

    # Below these, there is nothing to say. Named because both figures used
    # to answer anyway, with a number that looked like a measurement.
    MIN_MATCHES_FOR_CONSISTENCY = 5
    MIN_MATCHES_FOR_TRAJECTORY = 3

    @staticmethod
    def _ratings(performance_history: List[Dict]) -> List[float]:
        """The ratings a history actually carries.

        It used to read `p.get("rating", 0)`, so a match with no rating
        entered the arithmetic as nought. In the consistency figure that
        inflated the spread and reported a steady player as Inconsistent;
        in the trajectory it dragged the regression down and reported him
        as Declining. Both are confident verdicts produced by a gap in the
        log, and Declining is the worse of the two because nothing about it
        looks like a default.
        """
        salida = []
        for match in performance_history or []:
            value = match.get("rating")
            if isinstance(value, (int, float)) and not isinstance(value, bool):
                salida.append(float(value))
        return salida

    def _calculate_consistency(self, performance_history: List[Dict]) -> Dict:
        """How steady the player's ratings are, or nothing.

        `{"rating": "Insufficient data", "score": 0}` put the words and the
        number in contradiction: the page read "Insufficient data" above
        "Score: 0/100", which is the score of a maximally erratic player.
        Eighty-five of the hundred and one players loaded sit below the gate,
        so this was the common case, not the edge one.
        """
        ratings = self._ratings(performance_history)
        if len(ratings) < self.MIN_MATCHES_FOR_CONSISTENCY:
            return {
                "rating": None,
                "score": None,
                "basis": (
                    "Not assessed: %d rated appearance%s, and consistency "
                    "needs %d to mean anything."
                    % (len(ratings), "" if len(ratings) == 1 else "s",
                       self.MIN_MATCHES_FOR_CONSISTENCY)
                ),
            }

        considered = ratings[-10:]
        std_dev = float(np.std(considered))

        if std_dev < 0.3:
            rating, score = "Very Consistent", 90
        elif std_dev < 0.5:
            rating, score = "Consistent", 75
        elif std_dev < 0.8:
            rating, score = "Moderately Consistent", 60
        else:
            rating, score = "Inconsistent", 40

        return {
            "rating": rating,
            "score": score,
            "basis": ("Spread of %.2f across %d rated appearances."
                      % (std_dev, len(considered))),
        }

    def _analyze_form_trajectory(self, performance_history: List[Dict]) -> Dict:
        """Which way recent form is going, or nothing.

        "Insufficient data" came back with `direction: "neutral"` and no
        slope at all - a verdict beside the statement that there was no
        verdict, and a missing key the interface typed as a number.
        """
        ratings = self._ratings(performance_history)
        if len(ratings) < self.MIN_MATCHES_FOR_TRAJECTORY:
            return {
                "trend": None,
                "direction": None,
                "slope": None,
                "basis": (
                    "Not assessed: %d rated appearance%s, and a trend needs "
                    "%d." % (len(ratings), "" if len(ratings) == 1 else "s",
                             self.MIN_MATCHES_FOR_TRAJECTORY)
                ),
            }

        recent = ratings[-5:]
        slope = float(np.polyfit(np.arange(len(recent)), recent, 1)[0])

        if slope > 0.1:
            trend, direction = "Improving", "positive"
        elif slope < -0.1:
            trend, direction = "Declining", "negative"
        else:
            trend, direction = "Stable", "neutral"

        return {
            "trend": trend,
            "direction": direction,
            "slope": slope,
            "basis": ("Fitted over the last %d rated appearances."
                      % len(recent)),
        }

    def generate_tactical_analysis(
        self, player_data: Dict, team_data: Dict, org_ids=None
    ) -> Dict:
        """How this player fits this club's shape and its declared style."""
        position = player_data.get("position") or ""
        peers = self._position_peer_metrics(position, org_ids)

        return {
            "formation_compatibility": self._assess_formation_fit(
                position,
                team_data.get("formation"),
                team_data.get("requirements"),
            ),
            "style_compatibility": self._assess_style_fit(player_data, team_data, peers),
            "style_basis": self._style_basis(team_data),
            "role_suitability": self._assess_role_suitability(player_data, team_data),
            "tactical_flexibility": self._assess_flexibility(player_data),
            "peer_group": {
                "position": position,
                "size": len(peers),
                "sufficient": len(peers) >= self.MIN_PEERS_FOR_PERCENTILE,
            },
        }

    FORMATION_POSITIONS = {
        "4-3-3": ["GK", "RB", "CB", "CB", "LB", "CDM", "CM", "CM", "RW", "ST", "LW"],
        "4-2-3-1": ["GK", "RB", "CB", "CB", "LB", "CDM", "CDM", "RM", "CAM", "LM", "ST"],
        "3-5-2": ["GK", "CB", "CB", "CB", "RM", "CM", "CDM", "CM", "LM", "ST", "ST"],
    }

    # Roles that cover the same ground under a different name. Without this,
    # the verdict measured the vocabulary the formation happened to be
    # written in: a centre midfielder was "Perfect" in a 4-3-3 and needed
    # "positional adjustment" in a 4-2-3-1, whose midfield this table spells
    # CDM/CDM/CAM. A 4-2-3-1 plays centre midfielders. The notation does not.
    ROLE_EQUIVALENTS = {
        "CM": ("CDM", "CAM"), "CDM": ("CM",), "CAM": ("CM",),
        "RW": ("RM",), "RM": ("RW",),
        "LW": ("LM",), "LM": ("LW",),
        "ST": ("CF",), "CF": ("ST",),
        "RB": ("RWB",), "RWB": ("RB",),
        "LB": ("LWB",), "LWB": ("LB",),
    }

    def _assess_formation_fit(
        self, position: str, formation: Optional[str], requirements: Optional[Dict] = None
    ) -> Dict:
        """Whether the club's shape has a place for this position.

        This returns no score, and that is the fix. It used to return 100,
        80, 60 or 50 and the screen printed the number with a percent sign.
        Nothing was divided by anything: 100 meant "the string 'CB' appears
        in a list of eleven strings". Since a 4-3-3 contains centre-backs,
        every centre-back was "100% compatible" with every 4-3-3 club - the
        figure described the formation, not the player, and was identical
        for a world-class defender and a poor one. Across the twenty clubs
        and thirteen positions, 68% of all pairs returned exactly 100.

        A set-membership test should look like one. So: a verdict, the
        equivalence that earned it, and separately whether the club has
        actually declared a need at this position.
        """
        declared = ((requirements or {}).get("positions") or [])
        club_needs = (position in declared) if declared else None

        if formation not in self.FORMATION_POSITIONS:
            return {
                "fit": None,
                "formation": formation,
                "note": "This club's formation is not recorded, so no positional verdict is made.",
                "club_needs_position": club_needs,
                "basis": "Needs: the club's formation.",
            }

        slots = self.FORMATION_POSITIONS[formation]
        if position in slots:
            fit = "Natural"
            note = "%s is a starting role in the club's %s." % (position, formation)
        else:
            covering = [r for r in self.ROLE_EQUIVALENTS.get(position, ()) if r in slots]
            if covering:
                fit = "Covered"
                note = "The %s has no %s slot, but %s covers the same ground." % (
                    formation, position, "/".join(covering)
                )
            else:
                fit = "Out of formation"
                note = "The %s fields no %s or equivalent role." % (formation, position)

        return {
            "fit": fit,
            "formation": formation,
            "note": note,
            "club_needs_position": club_needs,
            "basis": (
                "Formation is a declared club profile, not a measurement. "
                "Positional need is declared by the club."
            ),
        }

    def _style_basis(self, team_data: Dict) -> Dict:
        """What the style judgement rests on, curated and measured side by side.

        The fit still uses the curated profile. The measured one is reported
        beside it rather than substituted for it, because territory read off a
        single tournament is confounded with game state: a side that is losing
        pushes up, a side that is winning sits back. Over a full league season
        that averages out and the measurement becomes the better input. Until
        then, swapping a known bias for a hidden one would not be an
        improvement, and showing both lets the reader judge.
        """
        derived = (team_data.get("spatial_profile") or {}).get("style") or {}
        return {
            "used_for_fit": "declared club profile (curation)",
            "measured_territory": derived.get("territory"),
            "measured_progression": derived.get("progression"),
            "measured_from": derived.get("basis"),
            "passes_measured": derived.get("passes_counted"),
            "caveat": (
                "Measured style is reported for reference, not used in the score: "
                "territory over a single tournament reflects game state as much as "
                "intent."
            ) if derived else "No measured style available for this club.",
        }

    # What each declared club trait asks of a player, and the measured metric
    # that answers it. Pressing has no answer on this source: there is no
    # tracking block, so work rate cannot be ranked. It stays in the table so
    # the report can name the demand it could not score, rather than quietly
    # scoring the player on half the question.
    STYLE_DEMANDS = (
        ("possession", ("passing", "completion_rate"), "keeping the ball"),
        ("pressing_intensity", ("movement", "distance_covered_per_90"),
         "covering ground off the ball"),
    )

    def _assess_style_fit(
        self, player_data: Dict, team_data: Dict, peers: Optional[List[Dict]] = None
    ) -> Dict:
        """Fit as a demand-weighted mean, on a scale every club shares.

        The old version started at zero and added 25 for each of two
        thresholds the club had to clear: possession above 0.60, pressing
        above 0.70. A player at a club that cleared neither could not score
        above zero however good they were, and twelve of the twenty seeded
        clubs clear neither. The number was not measuring the player; it was
        measuring how extreme the club's declared style is, and a zero at
        Monterrey meant something entirely different from a zero at City.
        A score whose ceiling moves with the subject cannot be compared
        across subjects, which is the one thing a score is for.

        The demand is now continuous - how far the club sits above neutral,
        max(v - 0.5, 0) x 2 - and the player's answer is a percentile among
        same-position peers, not a pass/fail against an absolute line. The
        fit is the weighted mean of those answers over the demands that
        could be scored, so it runs 0 to 100 for every club alike, and the
        report states what share of the club's declared demand that mean
        actually covers.
        """
        peers = peers if peers is not None else []
        style = team_data.get("playing_style") or {}
        metrics = player_data.get("metrics") or {}

        demands = []
        for field, path, asks in self.STYLE_DEMANDS:
            declared = style.get(field)
            if not isinstance(declared, (int, float)) or isinstance(declared, bool):
                continue
            weight = max(float(declared) - 0.5, 0.0) * 2
            if weight <= 0:
                continue
            value = (metrics.get(path[0]) or {}).get(path[1])
            demands.append({
                "trait": field,
                "asks": asks,
                "weight": round(weight, 3),
                "standing": self._metric_percentile(value, path, peers),
            })

        player_style = self._determine_player_style(player_data, peers)
        total_weight = sum(d["weight"] for d in demands)
        scored = [d for d in demands if d["standing"] is not None]
        scored_weight = sum(d["weight"] for d in scored)

        base = {
            "player_style": player_style["label"],
            "player_style_basis": player_style["basis"],
            "team_style": style,
            "demands": demands,
        }

        if total_weight <= 0:
            base.update({
                "compatibility_score": None,
                "demand_share": None,
                "notes": [],
                "basis": (
                    "Not assessed: this club's declared profile sits at or below "
                    "neutral on both possession and pressing, so it makes no "
                    "stylistic demand to score against."
                ),
            })
            return base

        if not scored:
            unscored = ", ".join(d["asks"] for d in demands)
            base.update({
                "compatibility_score": None,
                "demand_share": 0.0,
                "notes": [],
                "basis": (
                    "Not assessed: this club asks for %s, and this source carries "
                    "nothing to rank the player on it." % unscored
                ),
            })
            return base

        fit = sum(d["weight"] * d["standing"] for d in scored) / scored_weight
        share = scored_weight / total_weight

        notes = [
            "%s: %s percentile among same-position peers"
            % (d["asks"].capitalize(), ordinal(d["standing"]))
            for d in scored
        ]
        missing = [d for d in demands if d["standing"] is None]
        for d in missing:
            notes.append(
                "%s: not assessed, this source carries no measure of it"
                % d["asks"].capitalize()
            )

        base.update({
            "compatibility_score": round(fit, 1),
            "demand_share": round(share, 3),
            "notes": notes,
            "basis": (
                "Weighted mean over %d of this club's %d declared demands, "
                "covering %.0f%% of the demand it states. Percentiles are "
                "against %d same-position peers."
                % (len(scored), len(demands), share * 100, len(peers))
            ),
        })
        return base

    # Traits a player can stand out on, each answered by one measured metric.
    STYLE_TRAITS = (
        ("Creator", ("passing", "key_passes_per_90")),
        ("Goal threat", ("shooting", "goals_per_90")),
        ("Ball winner", ("defensive", "tackles_per_90")),
        ("Progressor", ("passing", "progressive_passes_per_90")),
    )
    DISTINCTIVE_PERCENTILE = 70.0

    def _determine_player_style(
        self, player_data: Dict, peers: Optional[List[Dict]] = None
    ) -> Dict:
        """The trait this player stands out on, relative to their position.

        The old cascade tested absolute rates - more than 2.5 key passes,
        more than 3.0 shots, more than 3.0 tackles - and fell through to
        "Balanced". Those lines are high enough that almost nobody clears
        them, so almost every player in the product was labelled Balanced,
        which reads as a measured equilibrium and was in fact the absence of
        any measurement at all. Its fourth branch read a tracking field this
        source does not carry, so it could never fire.

        A trait is now distinctive if the player ranks in the top 30% of
        their own position on it. With no peer group to rank against, there
        is no label.
        """
        peers = peers if peers is not None else []
        metrics = player_data.get("metrics") or {}

        standings = []
        for label, path in self.STYLE_TRAITS:
            value = (metrics.get(path[0]) or {}).get(path[1])
            pct = self._metric_percentile(value, path, peers)
            if pct is not None:
                standings.append((pct, label))

        if not standings:
            return {
                "label": None,
                "basis": (
                    "Not assessed: fewer than %d same-position peers to rank against."
                    % self.MIN_PEERS_FOR_PERCENTILE
                ),
            }

        standings.sort(reverse=True)
        top_pct, top_label = standings[0]

        if top_pct < self.DISTINCTIVE_PERCENTILE:
            return {
                "label": "No standout trait",
                "basis": (
                    "Below the %s percentile of same-position peers on every "
                    "trait measured; highest is %s at the %s."
                    % (ordinal(self.DISTINCTIVE_PERCENTILE), top_label.lower(),
                       ordinal(top_pct))
                ),
            }

        return {
            "label": top_label,
            "basis": (
                "%s percentile among same-position peers on %s."
                % (ordinal(top_pct), top_label.lower())
            ),
        }

    ROLE_DEFINITIONS = {
        "ST": {
            "Poacher": [
                (("shooting", "goals_per_90"), 0.40, 40, "Consistent goal output"),
                (("shooting", "conversion_rate"), 0.15, 35, "Clinical finishing"),
                (("shooting", "xG_per_shot"), 0.15, 25, "Gets into high-value positions"),
                # A poacher is defined as much by what they do NOT do: heavy
                # creative involvement belongs to a different role.
                (("passing", "key_passes_per_90"), 1.50, -25, "Creates too much for a pure poacher"),
            ],
            "Complete Forward": [
                (("shooting", "goals_per_90"), 0.30, 30, "Scores regularly"),
                (("shooting", "assists_per_90"), 0.20, 25, "Brings others into play"),
                (("passing", "key_passes_per_90"), 1.20, 25, "Creates for teammates"),
                (("passing", "completion_rate"), 0.75, 20, "Holds the ball up well"),
            ],
            "Pressing Forward": [
                (("defensive", "tackles_per_90"), 0.80, 35, "Defends from the front"),
                (("defensive", "interceptions_per_90"), 0.50, 30, "Cuts off passing lanes"),
                (("shooting", "shots_per_90"), 2.00, 35, "Still a threat on goal"),
            ],
        },
        "WINGER": {
            "Inverted Winger": [
                (("shooting", "shots_per_90"), 2.00, 35, "Cuts inside to shoot"),
                (("shooting", "goals_per_90"), 0.25, 35, "Scores from wide"),
                (("passing", "key_passes_per_90"), 1.50, 30, "Creates while drifting in"),
            ],
            "Traditional Winger": [
                (("shooting", "assists_per_90"), 0.20, 40, "Delivers from wide"),
                (("passing", "key_passes_per_90"), 1.80, 35, "High chance creation"),
                (("passing", "progressive_passes_per_90"), 4.00, 25, "Advances play down the flank"),
            ],
            "Wide Midfielder": [
                (("defensive", "tackles_per_90"), 1.20, 35, "Tracks back"),
                (("passing", "completion_rate"), 0.80, 35, "Keeps possession"),
                (("passing", "progressive_passes_per_90"), 3.50, 30, "Links the line"),
                (("shooting", "shots_per_90"), 2.00, -15, "Shoots more than a wide midfielder would"),
            ],
        },
        "CM": {
            "Deep-Lying Playmaker": [
                (("passing", "completion_rate"), 0.86, 40, "Excellent distribution"),
                (("passing", "progressive_passes_per_90"), 5.50, 35, "Dictates tempo"),
                (("passing", "pass_difficulty_score"), 0.18, 25, "Attempts demanding passes"),
            ],
            "Box-to-Box": [
                (("defensive", "tackles_per_90"), 2.00, 30, "Wins the ball back"),
                (("passing", "progressive_passes_per_90"), 4.50, 25, "Drives play forward"),
                (("shooting", "goals_per_90"), 0.15, 25, "Arrives in the box"),
                (("defensive", "interceptions_per_90"), 1.50, 20, "Reads the game"),
            ],
            "Advanced Playmaker": [
                (("passing", "key_passes_per_90"), 1.80, 40, "Unlocks defences"),
                (("shooting", "assists_per_90"), 0.20, 35, "End product"),
                (("passing", "completion_rate"), 0.82, 25, "Reliable in traffic"),
            ],
        },
        "CDM": {
            "Ball-Winning Midfielder": [
                (("defensive", "tackles_per_90"), 2.50, 40, "High tackle volume"),
                (("defensive", "interceptions_per_90"), 2.00, 35, "Breaks up attacks"),
                (("passing", "completion_rate"), 0.80, 25, "Recycles possession"),
            ],
            "Regista": [
                (("passing", "completion_rate"), 0.88, 40, "Controls the game"),
                (("passing", "progressive_passes_per_90"), 5.00, 35, "Launches attacks"),
                (("passing", "key_passes_per_90"), 1.00, 25, "Sees the killer pass"),
            ],
            "Anchor Man": [
                (("defensive", "interceptions_per_90"), 2.20, 40, "Screens the defence"),
                (("passing", "completion_rate"), 0.85, 35, "Safe in possession"),
                (("defensive", "tackles_per_90"), 1.80, 25, "Solid in the duel"),
                (("shooting", "goals_per_90"), 0.15, -15, "Ventures forward beyond the anchor role"),
            ],
        },
        "FULLBACK": {
            "Attacking Full-Back": [
                (("passing", "key_passes_per_90"), 1.00, 35, "Creates from the flank"),
                (("shooting", "assists_per_90"), 0.15, 35, "End product from wide"),
                (("passing", "progressive_passes_per_90"), 4.50, 30, "Carries play forward"),
            ],
            "Defensive Full-Back": [
                (("defensive", "tackles_per_90"), 2.00, 40, "Strong one-on-one"),
                (("defensive", "interceptions_per_90"), 1.80, 35, "Reads wide threats"),
                (("passing", "completion_rate"), 0.82, 25, "Keeps it simple"),
                (("shooting", "assists_per_90"), 0.15, -20, "Attacks more than the role asks"),
            ],
            "Wing-Back": [
                (("passing", "progressive_passes_per_90"), 4.00, 30, "Covers the whole flank"),
                (("defensive", "tackles_per_90"), 1.50, 30, "Defends the channel"),
                (("passing", "key_passes_per_90"), 0.80, 20, "Contributes going forward"),
                (("passing", "completion_rate"), 0.78, 20, "Secure under pressure"),
            ],
        },
    }

    ROLE_DEFINITIONS["CAM"] = {
        "Playmaker": [
            (("passing", "key_passes_per_90"), 2.00, 35, "Excellent chance creation"),
            (("passing", "completion_rate"), 0.85, 25, "High passing accuracy"),
            (("passing", "progressive_passes_per_90"), 5.00, 25, "Strong progressive passing"),
            (("passing", "pass_difficulty_score"), 0.18, 15, "Attempts demanding passes"),
        ],
        "Shadow Striker": [
            (("shooting", "shots_per_90"), 2.50, 35, "High goal threat"),
            (("shooting", "goals_per_90"), 0.30, 35, "Arrives in the box"),
            (("shooting", "conversion_rate"), 0.15, 30, "Clinical finishing"),
            (("passing", "progressive_passes_per_90"), 5.00, -20, "Operates deeper than the role"),
        ],
        "Wide Playmaker": [
            (("passing", "key_passes_per_90"), 1.80, 30, "Creates from wide areas"),
            (("passing", "progressive_passes_per_90"), 4.00, 25, "Carries play forward"),
            (("shooting", "assists_per_90"), 0.20, 25, "End product in the final third"),
            (("passing", "completion_rate"), 0.78, 20, "Reliable in tight areas"),
        ],
    }

    # Stopper previously scored on aerial duels and blocks, neither of which
    # this data source provides, so every defender scored 0 for it.
    ROLE_DEFINITIONS["CB"] = {
        "Ball Playing Defender": [
            (("passing", "completion_rate"), 0.88, 35, "Excellent distribution"),
            (("passing", "progressive_passes_per_90"), 3.00, 30, "Breaks lines with passing"),
            (("defensive", "tackles_per_90"), 2.00, 20, "Solid defensive base"),
            (("passing", "pass_difficulty_score"), 0.15, 15, "Comfortable with demanding passes"),
        ],
        "Stopper": [
            (("defensive", "tackles_per_90"), 2.50, 40, "High tackle volume"),
            (("defensive", "interceptions_per_90"), 2.00, 30, "Steps in to break play up"),
            (("passing", "completion_rate"), 0.80, 30, "Keeps it simple and secure"),
            (("passing", "progressive_passes_per_90"), 4.00, -20, "More builder than destroyer"),
        ],
        "Sweeper": [
            (("defensive", "interceptions_per_90"), 2.50, 35, "Reads danger early"),
            (("passing", "completion_rate"), 0.88, 30, "Composed in possession"),
            (("passing", "progressive_passes_per_90"), 4.00, 20, "Starts attacks from the back"),
            (("defensive", "tackles_per_90"), 2.50, -15, "Dives in more than a sweeper should"),
        ],
    }

    ROLE_POSITION_MAP = {
        "CAM": "CAM", "CB": "CB",
        "ST": "ST", "LW": "WINGER", "RW": "WINGER", "RM": "WINGER", "LM": "WINGER",
        "CM": "CM", "CDM": "CDM", "RB": "FULLBACK", "LB": "FULLBACK",
    }

    def _score_role_from_definition(self, player_data: Dict, criteria: list) -> Dict:
        """Score a role on a sliding scale rather than pass/fail.

        All-or-nothing scoring made elite players hit 100 in several roles at
        once, so the "best role" came down to dictionary order rather than the
        data. Credit now scales with the distance from the threshold: half the
        threshold earns nothing, meeting it earns half the points, and 1.5x
        earns them all. Factors are only claimed when the player genuinely
        clears the bar.
        """
        metrics = player_data.get("metrics", {})
        # Every metric a role reads is one merge_metrics will fill in when the
        # source carries nothing, and this read them without asking which was
        # which - so a role could be scored on Kumu's own stand-ins and
        # published as a compatibility percentage. Three other sections
        # already consult this record; this was the fourth that should.
        rellenos = player_data.get("metrics_filled") or {}

        score = 0.0
        evaluables = 0.0   # positive points whose metric was actually measured
        piso_pendiente = 0.0    # negative points nobody could assess
        techo_pendiente = 0.0   # positive points nobody could assess
        factors = []
        for (category, key), threshold, points, label in criteria:
            value = metrics.get(category, {}).get(key)
            medido = (
                key not in (rellenos.get(category) or [])
                and isinstance(value, (int, float))
                and threshold > 0
            )
            if not medido:
                # What this criterion could still be worth, at its best and at
                # its worst. A negative criterion describes a trait that works
                # against the role, so unmeasured it can only cost.
                if points > 0:
                    techo_pendiente += points
                else:
                    piso_pendiente += points
                continue
            evaluables += max(points, 0)
            ratio = float(value) / float(threshold)
            credit = max(0.0, min((ratio - 0.5) / 1.0, 1.0))
            score += points * credit
            # Negative criteria describe traits that work against the role, so
            # they never count as a strength in the report.
            if points > 0 and ratio >= 1.0:
                factors.append(label)

        bruto = max(0, round(score))
        return {
            "score": bruto,
            # The points this source could weigh at all. Naming it is what
            # turns the score back into a fraction of something real.
            "assessable": round(evaluables),
            # The range the finished score must fall in once the unmeasured
            # criteria are known. With full data the two meet at the score.
            "floor": max(0, round(score + piso_pendiente)),
            "ceiling": max(0, round(score + techo_pendiente)),
            "factors": factors,
        }

    def _assess_role_suitability(self, player_data: Dict, team_data: Dict) -> Dict:
        """Assess suitability for specific tactical roles"""
        position = player_data["position"]

        role_scores = {}

        group = self.ROLE_POSITION_MAP.get(position)
        for role_name, criteria in self.ROLE_DEFINITIONS.get(group, {}).items():
            role_scores[role_name] = self._score_role_from_definition(player_data, criteria)

        # Picking the best role by raw score assumes every criterion nobody
        # could measure scored zero, which is the same absence-as-zero the
        # rest of this report refuses. Picking by share instead is unbiased
        # but noisy: a role resting on one measured criterion would beat a
        # thoroughly measured one on thin evidence, and taking the maximum
        # over estimates of unequal precision systematically favours the
        # noisy one.
        #
        # So the roles are not compared as numbers but as intervals. A role
        # leads only when the least it can finish on is strictly above the
        # most any other can reach - at or above would let a role whose worst
        # case ties another's best case win, and max() would then break that
        # tie by dictionary order. With complete data every interval collapses to
        # a point and this is the ordinary comparison; with thin data it
        # declines, which is the honest answer rather than a ranking of
        # guesses.
        if not role_scores:
            return {
                "best_role": None,
                "role_scores": {},
                "recommendation": None,
                "basis": "No roles are defined for this position.",
            }

        lider = max(role_scores.items(), key=lambda x: x[1]["floor"])
        techo_rival = max(
            (d["ceiling"] for n, d in role_scores.items() if n != lider[0]),
            default=0,
        )
        if lider[1]["floor"] > techo_rival:
            return {
                "best_role": lider[0],
                "role_scores": role_scores,
                "recommendation": (
                    f"Best suited as {lider[0]}, scoring {lider[1]['score']} "
                    f"of the {lider[1]['assessable']} points this source can "
                    f"weigh for that role"
                ),
                "basis": None,
            }

        disputa = sorted(
            n for n, d in role_scores.items()
            if d["ceiling"] >= lider[1]["floor"]
        )
        return {
            "best_role": None,
            "role_scores": role_scores,
            "recommendation": None,
            "basis": (
                "No best role: the criteria this source carries cannot "
                "separate " + ", ".join(disputa) + ". Each could still finish "
                "ahead of the others once the metrics nobody measured are "
                "supplied."
            ),
        }

    def _assess_flexibility(self, player_data: Dict) -> Dict:
        """Assess player's tactical flexibility"""
        position = player_data["position"]

        # Define position versatility
        versatility_map = {
            "CAM": ["CM", "RW", "LW", "CF"],
            "CB": ["RB", "LB", "CDM"],
            "CM": ["CAM", "CDM", "RM", "LM"],
            "ST": ["RW", "LW", "CAM"],
            "RW": ["RWB", "RM", "ST"],
            "LW": ["LWB", "LM", "ST"],
        }

        alternative_positions = versatility_map.get(position, [])

        # Versatility needs both the roles a position allows AND output that
        # supports them. The previous version ignored metrics despite its
        # docstring, so every player in a position scored identically.
        metrics = player_data.get("metrics", {})
        breadth_refs = [
            (("passing", "completion_rate"), 0.85),
            (("passing", "progressive_passes_per_90"), 5.0),
            (("shooting", "goals_per_90"), 0.3),
            (("shooting", "assists_per_90"), 0.2),
            (("defensive", "tackles_per_90"), 2.0),
            (("defensive", "interceptions_per_90"), 2.0),
        ]
        contributions = [
            min(float(metrics.get(cat, {}).get(key)) / ref, 1.0)
            for (cat, key), ref in breadth_refs
            if isinstance(metrics.get(cat, {}).get(key), (int, float))
        ]
        breadth = float(np.mean(contributions)) if contributions else 0.5
        position_range = min(len(alternative_positions) * 20, 100)
        versatility_score = round(position_range * 0.6 + breadth * 100 * 0.4)

        return {
            "primary_position": position,
            "alternative_positions": alternative_positions,
            "versatility_score": min(versatility_score, 100),
            "tactical_flexibility": (
                "High"
                if versatility_score > 60
                else "Moderate" if versatility_score > 30 else "Low"
            ),
        }

    # C22: pricing anchors, previously inline magic numbers. Declared
    # curation calibrated to elite European football, not observed market data.
    ELITE_SPORTING_VALUE = 50_000_000    # sporting value of a 100-index player
    ELITE_COMMERCIAL_VALUE = 10_000_000  # commercial ceiling before age factor
    WEEKLY_WAGE_RATE = 0.002             # weekly wage as a share of market value

    # Reference values per role. Units: speed km/h, distance km per 90.
    PHYSICAL_REFERENCE = {
        "attack":   {"speed_kmh": 8.8, "distance_km": 10.5, "runs": 32},
        "midfield": {"speed_kmh": 8.3, "distance_km": 12.0, "runs": 35},
        "defense":  {"speed_kmh": 8.0, "distance_km": 10.0, "runs": 24},
    }

    PHYSICAL_GROUP = {
        "ST": "attack", "RW": "attack", "LW": "attack", "CAM": "attack",
        "CM": "midfield", "CDM": "midfield", "RM": "midfield", "LM": "midfield",
        "CB": "defense", "RB": "defense", "LB": "defense", "GK": "defense",
    }

    # What a feed has to carry before an athletic score means anything.
    MOVEMENT_INPUTS = ("average_speed", "distance_covered_per_90", "high_intensity_runs")

    def _movement(self, player_data: Dict) -> Dict:
        """The movement inputs, or None when the source does not carry them.

        An event feed records what happened to the ball, not how far a player
        ran. Reading these with `.get(key, 0)` turned "we do not know" into
        "zero", and zero over a reference value is a score of nought printed
        as if it were a measurement — which is how this report came to show a
        full athletic profile for a data source that has no tracking in it.

        A genuine zero passes: the test is whether the number is there, not
        whether it is large. When a provider API starts carrying these three
        fields, every score below starts working with no further change.

        Returns whichever of the three are present, and {} when none are.
        It used to be all or nothing, which was right while a source either
        had tracking or did not. Pose turns out to support the two rates -
        speed and distance are measured over the time a player was actually
        seen - and not the run count, which is a tally of bursts in the
        frames nearest the ball and inflates when scaled up from a partial
        window. Demanding all three threw away two sound figures to avoid
        one unsound one.
        """
        movement = (player_data.get("metrics") or {}).get("movement") or {}
        return {
            key: movement[key] for key in self.MOVEMENT_INPUTS
            if isinstance(movement.get(key), (int, float))
            and not isinstance(movement.get(key), bool)
        }

    # What an appearance has to carry before a goalkeeper can be rated.
    # Declared here as well as in `scoring` so the report can say what is
    # missing by name rather than "no data".
    GOALKEEPING_INPUTS = ("saves_per_90", "save_percentage",
                          "goals_prevented_per_90")

    def _is_goalkeeper(self, player_data: Dict) -> bool:
        return (player_data.get("position") or "").upper() == "GK"

    def _goalkeeping(self, player_data: Dict) -> Optional[Dict]:
        """The goalkeeping metrics, or None when the source has none.

        Sibling of `_movement`, and for the same reason: an event feed
        records what happened to the ball, not what a keeper did with the
        shots. Before this, a goalkeeper was rated on the outfield formula,
        which leaves five of its seven inputs at zero and scores him on his
        pass completion - and the report went on to print RECOMMENDED and
        "proceed with negotiations" over it.
        """
        metrics = (player_data.get("metrics") or {}).get("goalkeeping") or {}
        values = {k: metrics.get(k) for k in self.GOALKEEPING_INPUTS}
        if all(isinstance(v, (int, float)) for v in values.values()):
            return values
        return None

    def goalkeeping_basis(self, player_data: Dict) -> Optional[str]:
        """Why a goalkeeper carries no figures, or None if he does.

        Returns None for an outfield player too: nothing to explain.
        """
        if not self._is_goalkeeper(player_data):
            return None
        if self._goalkeeping(player_data) is not None:
            return None
        return (
            "Kumu does not rate this goalkeeper: the source carries no "
            "goalkeeping (saves, save percentage, goals prevented). Every "
            "other metric here describes outfield play, and scoring a keeper "
            "on them measures his distribution. Supply those three and the "
            "rating, the percentile and the recommendation all start working."
        )

    def generate_physical_profile(self, player_data: Dict) -> Dict:
        """Generate physical and athletic profile"""
        metrics = (player_data.get("metrics") or {}).get("movement") or {}

        # C14: one yardstick for every role penalised defenders and keepers,
        # who will never cover ground like a wide midfielder.
        # C15: units are declared here — speed in km/h, distance in km per 90.
        group = self.PHYSICAL_GROUP.get(player_data.get("position"), "midfield")
        ref = self.PHYSICAL_REFERENCE[group]

        # Each score where its own figure exists. All-or-nothing was right
        # while a source either had tracking or did not; pose carries the
        # two rates and not the run count, and refusing the lot to avoid
        # the one would have thrown away the two that are sound.
        SCORED_AGAINST = {
            "speed": ("average_speed", "speed_kmh"),
            "endurance": ("distance_covered_per_90", "distance_km"),
            "intensity": ("high_intensity_runs", "runs"),
        }
        movement = self._movement(player_data)
        athletic_scores: Dict[str, Dict[str, Any]] = {}
        for label, (field, reference) in SCORED_AGAINST.items():
            if field not in movement:
                continue
            score = min((movement[field] / ref[reference]) * 100, 100)
            athletic_scores[label] = {
                "score": score,
                "rating": self._rate_physical_attribute(score),
            }

        missing = [label for label in SCORED_AGAINST
                   if label not in athletic_scores]
        if not athletic_scores:
            athletic_basis = (
                "No athletic profile: this source carries no tracking data "
                "(distance, sprints, speed). Supply it and these scores appear."
            )
        else:
            mean = int(sum(a["score"] for a in athletic_scores.values())
                       / len(athletic_scores))
            athletic_basis = (
                f"Scored against {group} reference values, not against other "
                f"players. Mean {mean}/100 over {len(athletic_scores)} of "
                f"{len(SCORED_AGAINST)}."
            )
            if missing:
                athletic_basis += (
                    " No " + ", ".join(missing) + ": this source does not "
                    "carry " + ", ".join(SCORED_AGAINST[m][0] for m in missing)
                    + "."
                )

        # The report states elsewhere that age is not carried and that no
        # age-dependent judgement is made. This block used to call _age(),
        # which quietly substituted the pipeline's old stand-in 26, and then built "Physical
        # prime — 2 peak years remaining" out of it: an age-dependent
        # judgement on an age the same report had just declared unknown.
        if not self._has_age(player_data):
            age_analysis = {
                "current_age": None,
                "development_stage": None,
                "peak_years_remaining": None,
                "basis": "Age is not carried by this source, so no career-stage judgement is made.",
            }
        else:
            physical_age = self._age(player_data)
            age_analysis = self._career_stage(physical_age)

        return {
            "athletic_scores": athletic_scores,
            "athletic_scores_basis": athletic_basis,
            "physical_age_analysis": age_analysis,
            "injury_risk_factors": self._assess_injury_risk(player_data),
            "physical_comparison": athletic_basis,
        }

    def _career_stage(self, physical_age: int) -> Dict:
        """Career stage from a declared age. Never called without one."""
        if physical_age < 24:
            development_stage = "Still developing physically"
            peak_years_remaining = 5 + (28 - physical_age)
        elif physical_age <= 28:
            development_stage = "Physical prime"
            peak_years_remaining = 28 - physical_age
        elif physical_age <= 32:
            development_stage = "Experienced, slight physical decline possible"
            peak_years_remaining = max(0, 32 - physical_age)
        else:
            development_stage = "Veteran, manage physical load"
            peak_years_remaining = 0

        return {
            "current_age": physical_age,
            "development_stage": development_stage,
            "peak_years_remaining": peak_years_remaining,
            "basis": "From the age declared in the source.",
        }

    def _rate_physical_attribute(self, score: float) -> str:
        """Rate physical attribute based on score"""
        if score >= 90:
            return "Elite"
        elif score >= 75:
            return "Excellent"
        elif score >= 60:
            return "Good"
        elif score >= 40:
            return "Average"
        else:
            return "Below Average"

    def _assess_injury_risk(self, player_data: Dict) -> Dict:
        """Assess injury risk, or decline to when there is nothing to assess.

        Three inputs feed this: age, injury history and workload. With none of
        them the old version still returned a number — zero — and the report
        printed "Injury: 0% · Low Risk", which reads as a medical clearance and
        is really just an empty table. A risk of nought is not a finding about
        a footballer; it is the absence of inputs wearing a finding's clothes.

        The workload read was also unguarded: metrics["movement"][...] raised
        a KeyError for every player whose feed has no tracking block, which is
        all of them on the current source.
        """
        has_age = self._has_age(player_data)
        injury_history = player_data.get("injury_history") or []
        movement = self._movement(player_data)
        # .get, not [...]: `_movement` returns whichever figures exist, and
        # a source may carry the run count without the distance.
        workload = movement.get("distance_covered_per_90") if movement else None

        if not has_age and not injury_history and workload is None:
            return {
                "risk_level": None,
                "level": None,
                "risk_score": None,
                "score": None,
                "risk_factors": [],
                "mitigation_suggestions": [],
                "basis": (
                    "Not assessed: this source carries no age, no injury history "
                    "and no workload. Supply any of the three and a risk appears."
                ),
            }

        age = self._age(player_data) if has_age else None
        risk_score = 0
        risk_factors = []

        # Age factor
        if age is not None and age > 30:
            risk_score += 20
            risk_factors.append("Age over 30")
        elif age is not None and age > 28:
            risk_score += 10

        # Injury history
        recent_injuries = [i for i in injury_history if i.get("days_missed", 0) > 14]
        if len(recent_injuries) > 2:
            risk_score += 30
            risk_factors.append("Multiple recent injuries")
        elif len(recent_injuries) > 0:
            risk_score += 15
            risk_factors.append("Some injury history")

        # Workload
        if workload is not None and workload > 11.5:
            risk_score += 10
            risk_factors.append("Very high workload")

        # What the figure actually rests on, named on the figure itself. A
        # risk built from one input out of three is not the same claim as one
        # built from all three, and the reader is entitled to know which.
        considered = [
            name for name, present in (
                ("age", has_age),
                ("injury history", bool(injury_history)),
                ("workload", workload is not None),
            ) if present
        ]
        injury_level = "High" if risk_score > 40 else "Moderate" if risk_score > 20 else "Low"
        return {
            "risk_level": injury_level,
            "level": injury_level,
            "risk_score": risk_score,
            "score": risk_score,
            "risk_factors": risk_factors,
            "mitigation_suggestions": self._suggest_injury_mitigation(risk_factors),
            # A score of nought needs saying out loud. This model only adds:
            # age over 28, injuries lasting more than a fortnight, a workload
            # above 11.5km. A 22-year-old with no injury history and no
            # tracking data accumulates none of them and comes out at "0% ·
            # Low Risk · Assessed from age", which reads as a medical
            # clearance. It is the floor of a scale of flags, not a
            # probability, and the docstring above warns about this exact
            # reading for the case where there are no inputs at all - while
            # the case where the inputs are present and none of them fire
            # produced the same misleading nought.
            "basis": (
                "Assessed from " + ", ".join(considered) + "."
                + ("" if risk_score else
                   " None of the factors Kumü checks are present, so this is "
                   "the bottom of the scale rather than a clean bill of "
                   "health.")
            ),
        }

    def _suggest_injury_mitigation(self, risk_factors: List[str]) -> List[str]:
        """Suggest injury risk mitigation strategies"""
        suggestions = []

        if "Age over 30" in risk_factors:
            suggestions.append("Implement rotation policy")
            suggestions.append("Enhanced recovery protocols")

        if "Multiple recent injuries" in risk_factors:
            suggestions.append("Comprehensive medical assessment before signing")
            suggestions.append("Gradual integration into team")

        if "Very high workload" in risk_factors:
            suggestions.append("Monitor training loads carefully")
            suggestions.append("Strategic rest periods")

        return suggestions

    def generate_market_analysis(self, player_data: Dict, team_data: Dict, org_ids=None) -> Dict:
        """Generate market value and financial analysis"""
        if not self._can_price(player_data):
            return self._no_market_analysis(player_data)

        current_value = self._market_value(player_data)
        age = self._age(player_data) if self._has_age(player_data) else None
        # Not player_data["performance_index"]["value"]: that subscripted a
        # None whenever the index was absent and took the whole report down
        # with a TypeError. `_can_price` has already established that either
        # this exists or a client price does.
        performance_index = (
            (player_data.get("performance_index") or {}).get("value")
            or self.ASSUMED_INDEX
        )

        # Calculate value projections
        value_projections = self._project_market_value(current_value, age, performance_index)

        # Compare with similar players
        comparable_players = self._find_comparable_transfers(player_data, org_ids)

        # Calculate ROI potential.
        #
        # The return reads the projection's year 3 as the resale, so without a
        # projection there is no return either. Both are age-dependent and
        # both go together; _value_recommendation already says so in words
        # when the return is absent.
        roi_analysis = (
            self._calculate_roi_potential(player_data, team_data, value_projections)
            if value_projections else None
        )

        # The price comparison is made first and judged last: the verdict on
        # it needs the return, which is computed above.
        value_assessment = self._assess_value(
            current_value, comparable_players, player_data)
        value_assessment["recommendation"] = self._value_recommendation(
            value_assessment, roi_analysis)

        return {
            "current_market_value": current_value,
            "value_assessment": value_assessment,
            "value_projections": value_projections,
            "comparable_transfers": comparable_players,
            "roi_analysis": roi_analysis,
            "contract_recommendations": self._recommend_contract_structure(player_data, team_data),
            "financial_risk_assessment": self._assess_financial_risk(player_data, team_data),
            # Beside the valuation it describes, not inside the return. It
            # survives a declined projection, because the anchors are curated
            # whether or not the player has a birth date.
            "market_basis": self._market_basis(player_data, team_data),
            "basis": (
                None if value_projections else
                "No value projection and no return: both are statements about "
                "where a player is in his career, and this source carries no "
                "age for him. The current value and the peer comparison stand, "
                "because neither depends on it."
            ),
        }

    def _no_market_analysis(self, player_data: Dict) -> Dict:
        """The financial section when there is nothing to price from.

        Every figure below rests on a fee, and the fee rests on either a
        client's own price or an index. With neither, the honest output is the
        shape of the section with its figures absent and a line saying why -
        the same move the physical profile makes when a source carries no
        tracking. The alternative is a buyout clause, a wage and an opening
        offer all derived from a stand-in index of 50.
        """
        reason = (
            "No financial analysis: this player has no market value and no "
            "performance index to derive one from. An index needs three "
            "appearances; supply a fee, or more matches, and this section "
            "starts working."
        )
        return {
            "current_market_value": None,
            "value_assessment": None,
            "value_projections": None,
            "comparable_transfers": [],
            "roi_analysis": None,
            "contract_recommendations": None,
            "financial_risk_assessment": None,
            "basis": reason,
        }

    def _no_negotiation_strategy(self) -> Dict:
        """Same reasoning, one section further on.

        The opening offer is a fraction of the fee, so a negotiation built on
        an absent fee is a number dressed as a position.
        """
        reason = (
            "No negotiation strategy: it is built on a fee, and this player "
            "has none that was supplied or could be derived."
        )
        return {
            "negotiation_position": None,
            "offer_strategy": None,
            "key_negotiation_points": [],
            "leverage_factors": [],
            "timeline": None,
            "tactics": None,
            "contingency_plans": [],
            "basis": reason,
        }

    def _project_market_value(
        self, current_value: float, age: Optional[int], performance_index: float
    ) -> Optional[Dict]:
        """Project future market value, or decline without a career stage.

        Every band below is an age band: the whole projection is a statement
        about where a player sits in his career. Age arrived through _age(),
        which substituted the pipeline's old stand-in 26, so a player with no birth date was
        projected as a 26-year-old entering his prime - five years of
        compounding built on a constant, drawn as a chart.

        The report says on its masthead that no age-dependent judgement is
        made for such a player. This was the largest one in it.
        """
        if age is None:
            return None

        projections = {}

        cumulative_factor = 1.0
        for year in range(1, 6):
            future_age = age + year
            if future_age < 24:
                yearly_factor = 1.15  # Young player growth
            elif future_age <= 27:
                yearly_factor = 1.05  # Prime years
            elif future_age <= 30:
                yearly_factor = 0.95  # Slight decline
            else:
                yearly_factor = 0.85  # Significant decline

            # Compound each year at its own rate instead of applying the final
            # regime retroactively to every prior year.
            cumulative_factor *= yearly_factor
            performance_factor = 1.0 + (performance_index - 70) / 100

            projected_value = current_value * cumulative_factor * performance_factor
            projections[f"year_{year}"] = {
                "value": projected_value,
                "age": age + year,
                "change_pct": ((projected_value - current_value) / current_value) * 100,
            }

        return projections

    # How many positional peers to pull before filtering by market. The
    # closest three overall are frequently all in another market, so the
    # candidates are drawn wide and narrowed afterwards.
    PEER_CANDIDATES = 60
    PEERS_WANTED = 3

    def _find_comparable_transfers(self, player_data: Dict, org_ids=None) -> List[Dict]:
        """Positional peers from Kumu's own database, priced on the same scale.

        Values are Kumü estimates derived from performance, so these are peers
        for context, not observed transfer fees.

        The market filter is the point. Peers used to be the three nearest by
        index with no regard for where they play, and a player's value is the
        index multiplied by his market's anchor - €2.5M per index 100 in the
        A-League, €30M for international. Z. Clough, an A-League winger at
        €822K, was therefore compared against World Cup wingers of almost the
        same index and came out "95.4% below his peers", which the panel read
        as a bargain. Nearly all of that gap is the ratio between two anchors.
        It was a currency conversion presented as a discount.
        """
        position = player_data.get("position") or ""
        name = player_data.get("name") or ""
        idx = (player_data.get("performance_index") or {}).get("value")
        if not isinstance(idx, (int, float)):
            # Peers are chosen by closest index. With none, ordering by
            # distance to 0 picked the worst players Kumü holds and called
            # them comparable. No index, no comparable set.
            return []
        mercado = self._anchor_field(self._seller_anchor(player_data), "market")

        rows = self._query_db(
            """
            SELECT p.name, p.current_team, p.market_value, p.performance_index,
                   t.league
            FROM players p
            LEFT JOIN squad_memberships sm
                   ON sm.player_id = p.id AND sm.left_at IS NULL
            LEFT JOIN teams t ON t.id = sm.team_id
            WHERE p.position = :position AND p.name <> :name
              AND (p.performance_index->>'value') IS NOT NULL
              AND p.market_value IS NOT NULL
              AND p.organization_id IN :org_ids
            ORDER BY ABS((p.performance_index->>'value')::float - :idx) ASC
            LIMIT :candidatos
            """,
            {"position": position, "name": name, "idx": float(idx),
             "candidatos": self.PEER_CANDIDATES},
            org_ids,
        )

        from app.core import markets

        comparables = []
        for r in rows:
            if len(comparables) >= self.PEERS_WANTED:
                break
            pi = r[3] if isinstance(r[3], dict) else {}
            suyo = markets.market_of(r[4])
            if mercado is not None and suyo != mercado:
                continue
            comparables.append({
                "player": r[0],
                "position": position,
                "from_club": r[1],
                "transfer_fee": float(r[2] or 0),
                "performance_index": pi.get("value"),
                "market": suyo,
                "basis": "Kumu database peer (estimated value)",
            })
        return comparables

    @staticmethod
    def _declared_price(datos: Optional[Dict]) -> bool:
        """Whether this row's price came from outside Kumü.

        `players.market_value` is a bare Float. For the public population
        `pipeline/load.py` computed it from the index -

            base = 5_000_000 + (max(0.0, value - 50) ** 1.8) * 90_000

        - and nothing in the figure itself tells that apart from a price a
        client supplied. `players.market_value_source` carries the
        difference: the ingest stamps 'client' when a record arrives with
        its own price, the pipeline stamps 'kumu_estimate', and a row loaded
        before the column existed stays NULL. Only 'client' is a
        measurement. NULL is unknown provenance, which is not an estimate
        either, but is read here the same way: not a measurement.
        """
        return ((datos or {}).get("market_value_source") or "").lower() == "client"

    def _assess_value(self, current_value: float, comparable_players: List[Dict],
                      player_data: Optional[Dict] = None) -> Dict:
        """Assess if player represents good value against Kumü-valued peers.

        Not against transfers. Every comparable here is a row from Kumu's own
        database whose "fee" is Kumu's own estimated market value — each one
        carries basis="Kumu database peer (estimated value)" and says so. The
        reader-facing line nonetheless read "+6.5% vs similar transfers", two
        panels below a caveat stating that no observed transfer fee enters any
        calculation. One of the two was wrong, and it was not the caveat.
        """
        # Both sides of this comparison are Kumü's own estimate, produced
        # from the performance index by one formula, and the peers are chosen
        # by closest index. The ratio is therefore f(index) over f(the three
        # nearest indices), which is one by construction. The only thing that
        # ever made the figure interesting was comparing across markets - two
        # different anchors - and that was the defect, not the signal: it
        # reported an A-League winger as 95.4% below his peers.
        #
        # `derive_anchor` already refuses the public population's values for
        # calibrating anchors, for this exact reason. The same objection
        # applies here and nobody had made it.
        if not (self._declared_price(player_data)
                or any(self._declared_price(p) for p in comparable_players)):
            return {
                "assessment": "Not assessed",
                "recommendation": None,
                "value_ratio": None,
                "vs_comparables": None,
                "basis": (
                    "Not assessed: every price on both sides of this "
                    "comparison is Kumü's own estimate, derived from the "
                    "performance index by the same formula, and the peers "
                    "are the closest players by that same index. Comparing "
                    "them measures the formula, not the player - the "
                    "positional percentile above already says what this "
                    "would. Supply a price for this player or for one of his "
                    "positional peers and the comparison starts meaning "
                    "something."
                ),
            }

        fees = [
            p["transfer_fee"] for p in comparable_players
            if isinstance(p.get("transfer_fee"), (int, float)) and p["transfer_fee"] > 0
        ]
        if not fees:
            # np.mean([]) is nan, and nan / anything printed "nan% vs similar
            # transfers" on the page.
            return {
                "assessment": "Not assessed",
                "recommendation": None,
                "value_ratio": None,
                "vs_comparables": None,
                "basis": (
                    "No peers in this player's own market with an assessed "
                    "value were found, and peers from another market are "
                    "priced on another anchor, so the comparison would be a "
                    "currency conversion rather than a discount."
                ),
            }

        avg_comparable_fee = float(np.mean(fees))
        value_ratio = current_value / avg_comparable_fee

        # Labels describe what was computed - a price against other prices -
        # rather than passing judgement on it. "Undervalued" is a claim about
        # what a player is worth; this ratio only knows what Kumü estimated
        # for three other players in the same position and market. The
        # judgement, which needs the return as well, is made in
        # `_value_recommendation` once that figure exists.
        if value_ratio < 0.85:
            assessment = "Priced below peers"
        elif value_ratio < 1.15:
            assessment = "In line with peers"
        else:
            assessment = "Priced above peers"

        return {
            "assessment": assessment,
            "recommendation": None,
            "value_ratio": value_ratio,
            # Short: the label beside it already says these are valued peers,
            # and the basis below spells out what that means.
            "vs_comparables": f"{((value_ratio - 1) * 100):+.1f}% ({len(fees)} peers)",
            "market": next(
                (p.get("market") for p in comparable_players if p.get("market")),
                None),
            "basis": (
                f"Compared against {len(fees)} players in Kumü's database with the "
                f"closest index in the same position and the same market. Their "
                f"values are Kumü estimates, not observed transfer fees."
            ),
        }

    # What the price comparison says once the return is known. Keyed by the
    # label above so a new label cannot silently fall through to nothing.
    _VEREDICTO_POSITIVO = {
        "Priced below peers":
            "Cheaper than its valued peers, with a positive return over "
            "%(anos)d years.",
        "In line with peers":
            "Priced in line with its valued peers, with a positive return "
            "over %(anos)d years.",
        "Priced above peers":
            "More expensive than its valued peers, though the return over "
            "%(anos)d years is still positive.",
    }
    _VEREDICTO_NEGATIVO = {
        "Priced below peers":
            "Cheaper than its valued peers, but the return over %(anos)d "
            "years is negative. Cheap and worth buying are different claims, "
            "and only the first one is supported here.",
        "In line with peers":
            "Priced in line with its valued peers, and the return over "
            "%(anos)d years is negative.",
        "Priced above peers":
            "More expensive than its valued peers, and the return over "
            "%(anos)d years is negative.",
    }

    def _value_recommendation(self, valoracion: Optional[Dict],
                              roi: Optional[Dict]) -> Optional[str]:
        """What to do about the price, once the return is known.

        "Excellent value opportunity" came from the price ratio alone, so it
        was printed beside a projected ROI of -41.2%, a risk-adjusted -30.3%
        and "No breakeven", on one screen, for one player. The panel made a
        recommendation while displaying the evidence against it, and nothing
        in the code connected the two: `_assess_value` never saw the return
        and `_calculate_roi_potential` never saw the price comparison.
        """
        etiqueta = (valoracion or {}).get("assessment")
        if not etiqueta or etiqueta == "Not assessed":
            return None

        retorno = (roi or {}).get("roi_percentage")
        if not isinstance(retorno, (int, float)):
            return ("A price comparison only: no return was computed for this "
                    "signing, so nothing here says whether it pays back.")

        tabla = (self._VEREDICTO_POSITIVO if retorno > 0
                 else self._VEREDICTO_NEGATIVO)
        plantilla = tabla.get(etiqueta)
        if plantilla is None:
            return None
        return plantilla % {"anos": self.ROI_HORIZON_YEARS}

    # Years of contribution counted in the ROI. Declared curation: a typical
    # contract length over which a signing is expected to pay back.
    ROI_HORIZON_YEARS = 3

    def _calculate_roi_potential(
        self, player_data: Dict, team_data: Dict, projections: Optional[Dict]
    ) -> Optional[Dict]:
        """Calculate potential return on investment, or decline without one."""
        initial_investment = self._market_value(player_data)

        # The resale is read first, because without it there is no return to
        # compute and nothing below is worth running. It fell back to seventy
        # per cent of the fee - a thirty-point haircut nobody measured,
        # standing in for the one figure the whole return is built on. The
        # caller does not reach here without a projection now, and a
        # projection missing its third year is a bug, not a value to guess.
        resale_value = (projections or {}).get("year_3", {}).get("value")
        if not isinstance(resale_value, (int, float)):
            return None

        # Sporting and commercial value are FLOWS spread over the contract,
        # while resale is a STOCK realised at the end. The previous version
        # added all three as if they landed at once and compared that to the
        # fee, which produced returns above 200% for ordinary players — and sat
        # next to a projection chart showing the value falling. Breakeven, in
        # the same class, already divided by five: the two figures were built on
        # opposite assumptions. Both now share one horizon.
        horizon_years = self.ROI_HORIZON_YEARS
        sporting_value = self._estimate_sporting_value(player_data, team_data)
        commercial_value = self._estimate_commercial_value(player_data, team_data)

        annual_contribution = (sporting_value + commercial_value) / 5.0
        contribution_over_horizon = annual_contribution * horizon_years
        total_value = contribution_over_horizon + resale_value
        roi = (
            ((total_value - initial_investment) / initial_investment) * 100
            if initial_investment else 0.0
        )

        return {
            "roi_percentage": roi,
            "breakeven_period": self._calculate_breakeven(
                initial_investment, sporting_value, commercial_value
            ),
            "value_components": {
                "sporting_value": sporting_value,
                "commercial_value": commercial_value,
                "projected_resale_value": resale_value,
            },
            "risk_adjusted_roi": roi * (1 - self._calculate_risk_factor(player_data) / 100),
        }

    def _market_basis(self, player_data: Dict, team_data: Dict) -> Dict:
        """Which scale each side of the valuation was measured on.

        A cross-market move is expected to show a large return - that gap is
        the arbitrage being described - so the reader has to see that two
        scales were involved and whether either anchor is measured or still
        curation.

        This used to be returned inside the ROI, and that was the wrong
        home: it describes the valuation, not the return. When the return
        began declining for players with no age, the caveat went with it,
        and a report priced off a curated anchor stopped saying so - for
        the 351 players most likely to need the warning.
        """
        vendedor = self._seller_anchor(player_data)
        comprador = self._buyer_anchor(team_data)
        return {
            "fee_market": self._anchor_field(vendedor, "market"),
            "fee_anchor_source": self._anchor_field(vendedor, "source"),
            "value_market": self._anchor_field(comprador, "market"),
            "value_anchor_source": self._anchor_field(comprador, "source"),
            "cross_market": (
                self._anchor_field(vendedor, "market")
                != self._anchor_field(comprador, "market")
            ),
            "projected_index": self._projected_for(player_data, team_data),
        }

    def _estimate_sporting_value(self, player_data: Dict, team_data: Dict) -> float:
        """Estimate sporting value contribution"""
        # Simplified calculation based on performance impact
        performance_index = (self._index_value(player_data, "value")
                             or self.ASSUMED_INDEX)
        position_importance = {"ST": 1.2, "CAM": 1.1, "CM": 1.0, "CB": 0.9, "GK": 0.8}.get(
            player_data["position"], 1.0
        )

        # Valued at the index he is expected to post in the BUYER's league, not
        # the one he earned in his own. Without this a player from a weaker
        # league was assumed to perform identically everywhere, which is what
        # made a Chilean midfielder look like a Premier League bargain.
        from app.core import markets

        projected = markets.project_index(
            performance_index,
            self._anchor_field(self._seller_anchor(player_data), "market"),
            self._anchor_field(self._buyer_anchor(team_data), "market"),
        )
        effective_index = projected["value"] if projected["value"] is not None else performance_index

        base_sporting_value = (
            self._above_replacement(effective_index)
            * (self._anchor_field(self._buyer_anchor(team_data), "value") or 0)
            * position_importance
        )

        # Adjust for team needs
        if player_data["position"] in team_data.get("priority_positions", []):
            base_sporting_value *= 1.3

        return base_sporting_value

    def _estimate_commercial_value(self, player_data: Dict, team_data: Dict = None) -> float:
        """Estimate commercial value (merchandise, sponsorship, etc.)"""
        # Age scales marketability: a player entering his prime sells more
        # shirts than one leaving it. This read through _age(), which
        # substituted the pipeline's old stand-in 26, so a player with no birth date was scaled
        # as a twenty-six-year-old. Twenty-six lands on 1.0, so no published
        # figure moved - but the factor was arriving from an invented age
        # rather than from a decision, and the next person to shift these
        # bands would have shifted it for 351 players who have no age at all.
        #
        # No age, no scaling: a declared 1.0, the same way the volatility
        # term in _calculate_risk_factor is left out rather than scored.
        age_factor = (
            1.0 if not self._has_age(player_data)
            else 1.2 if self._age(player_data) < 25
            else 1.0 if self._age(player_data) < 30
            else 0.7
        )
        # No marketability data source exists, so this derives from on-pitch
        # performance instead of a field that was never populated (the old
        # default left commercial value depending only on age).
        # Marketability follows what he is expected to post AT the buyer, above
        # replacement: a player who will not start does not sell shirts there.
        projected = self._projected_for(player_data, team_data or {})
        marketability = self._above_replacement(projected.get("value"))

        # Same proportion to sporting value as at the elite reference, on the
        # buyer's scale: shirt sales in Santiago are not shirt sales in Madrid.
        ratio = self.ELITE_COMMERCIAL_VALUE / self.ELITE_SPORTING_VALUE
        anchor = self._buyer_anchor(team_data or {})["value"]
        return anchor * ratio * marketability * age_factor

    def _calculate_breakeven(
        self, investment: float, sporting_value: float, commercial_value: float
    ) -> str:
        """Calculate breakeven period"""
        annual_value = (sporting_value + commercial_value) / 5  # Assume 5-year impact

        if annual_value <= 0:
            return "No breakeven"

        years = investment / annual_value

        if years < 2:
            return "Less than 2 years"
        elif years < 3:
            return "2-3 years"
        elif years < 5:
            return "3-5 years"
        else:
            return "More than 5 years"

    def _calculate_risk_factor(self, player_data: Dict) -> float:
        """Calculate overall risk factor"""
        risk = 0

        # Age risk, left out entirely where the source carries no age - for
        # the same reason the volatility term below is left out. An age
        # nobody recorded is not an age under 28. This read through _age(),
        # which substituted the pipeline's old stand-in 26, and twenty-six clears both
        # thresholds, so a player with no birth date was scored as carrying
        # no age risk: a finding, where there was only an absence.
        if self._has_age(player_data):
            if self._age(player_data) > 28:
                risk += 15
            if self._age(player_data) > 30:
                risk += 20

        # Performance volatility. Absent for a player with too few
        # appearances to have a trend: no volatility is not zero volatility,
        # so the term is left out rather than scored as calm.
        volatility = self._index_value(player_data, "volatility")
        if volatility is not None:
            risk += volatility * 100

        # Injury history
        injury_count = len(player_data.get("injury_history", []))
        risk += min(injury_count * 10, 30)

        return min(risk, 80)  # Cap at 80% risk

    def _recommend_contract_structure(self, player_data: Dict, team_data: Dict) -> Dict:
        """Recommend a contract structure, declining the terms that need an age.

        Length, option years, sell-on and buyout all key off age, and age came
        through _age(), which substituted the pipeline's old stand-in 26 where the source carries
        none. A player nobody holds a birth date for was handed "4 years + 1
        optional, buyout at 2x value" - a contract recommendation assembled
        from a constant, on the same report whose masthead says no
        age-dependent judgement is made.

        The wage does not depend on age; it follows the player's value. So
        the section keeps the part it can still stand behind and declines the
        rest, rather than going dark over one missing field.
        """
        tiene_edad = self._has_age(player_data)
        age = self._age(player_data) if tiene_edad else None

        # Base recommendations on age and value
        if age is None:
            base_length = None
            option_years = 0
            sell_on_clause = None
            buyout_clause = None
        elif age < 24:
            base_length = 5
            option_years = 1
            sell_on_clause = True
            buyout_clause = self._market_value(player_data) * 2.5
        elif age < 28:
            base_length = 4
            option_years = 1
            sell_on_clause = False
            buyout_clause = self._market_value(player_data) * 2.0
        elif age < 31:
            base_length = 3
            option_years = 0
            sell_on_clause = False
            buyout_clause = self._market_value(player_data) * 1.5
        else:
            base_length = 2
            option_years = 0
            sell_on_clause = False
            buyout_clause = None

        # Calculate wage structure
        base_wage = self._calculate_base_wage(player_data, team_data)

        return {
            # Said here rather than left to be inferred from a number that
            # looks like every other number: a wage not scaled to the club
            # is a wage for a player, not an offer this club can make.
            "basis": " ".join(filter(None, [
                None if self._has_budget(team_data) else
                f"Wages are not adjusted to {team_data.get('name') or 'this club'}: "
                "the source it was loaded from records matches, not finances, "
                "so Kumu has no budget for it. The figures below are what a "
                "player of this value earns, not what this club can carry.",
                None if tiene_edad else
                "Contract length and clauses are not recommended: every one of "
                "them is set by career stage and this source carries no age. "
                "The wage stands, because it follows the player's value.",
            ])) or None,
            "contract_length": (
                None if base_length is None else
                f"{base_length} years{f' + {option_years} optional' if option_years else ''}"
            ),
            "wage_structure": {
                "base_weekly_wage": base_wage,
                "performance_bonus": base_wage * 0.25,
                "goal_bonus": (
                    10000 if player_data["position"] in ["ST", "CAM", "RW", "LW"] else 5000
                ),
                "clean_sheet_bonus": (
                    10000 if player_data["position"] in ["GK", "CB", "RB", "LB"] else 0
                ),
            },
            "clauses": {
                "buyout_clause": buyout_clause,
                # None, not 0. A sell-on of zero is a term somebody chose;
                # this is a term nobody could choose.
                "sell_on_percentage": (
                    None if sell_on_clause is None else (20 if sell_on_clause else 0)
                ),
                "performance_escalators": "Recommended",
                "injury_protection": (
                    None if age is None else
                    ("Essential" if age > 28 else "Recommended")
                ),
            },
            "total_package_value": (
                None if base_length is None else
                self._calculate_total_package(
                    base_length, base_wage, self._market_value(player_data)
                )
            ),
        }

    def _calculate_base_wage(self, player_data: Dict, team_data: Dict) -> float:
        """Calculate recommended base wage.

        The wage follows the player's value; the budget only scales it to
        what this club can carry. With no budget there is no scaling to
        apply, so the figure is what a player of this value earns and the
        section says it is unadjusted - rather than, as before, dividing
        None by two hundred million.
        """
        value_based_wage = self._market_value(player_data) * self.WEEKLY_WAGE_RATE
        if not self._has_budget(team_data):
            return value_based_wage
        budget_factor = min(team_data["budget"] / 200000000, 1.5)
        return value_based_wage * budget_factor

    def _calculate_total_package(
        self, years: int, weekly_wage: float, transfer_fee: float
    ) -> float:
        """Calculate total investment package"""
        annual_wage = weekly_wage * 52
        total_wages = annual_wage * years

        # Add typical bonuses and fees
        signing_bonus = transfer_fee * 0.1
        agent_fees = transfer_fee * 0.05

        return transfer_fee + total_wages + signing_bonus + agent_fees

    def _assess_financial_risk(self, player_data: Dict, team_data: Dict) -> Dict:
        """Assess financial risk of the transfer.

        Reached from the risk assessment as well as the financial section, so
        it needs its own guard: without one it priced an unpriceable player
        from the stand-in index and reported 100% of budget - a real
        calculation on an invented fee, which reads as a measured verdict
        rather than as the absence it is.

        The ratio has two halves and only the fee was guarded. A club loaded
        from a match feed has no budget, and `else 0` turned that into 0% and
        "Low Risk": the safest-looking card on the page, produced by knowing
        nothing. It then entered the overall average and pulled it down, so
        Brisbane Roar - whose finances Kumü has never seen - read as the
        lower-risk signing. An absence must not be the favourable answer.
        """
        if not self._can_price(player_data):
            return {
                "risk_level": None,
                "risk_description": None,
                "score": None,
                "level": None,
                "budget_impact": None,
                "mitigation_strategies": [],
                "basis": "Not assessed: there is no fee to weigh against the "
                         "budget, supplied or derived.",
            }

        if not self._has_budget(team_data):
            return {
                "risk_level": None,
                "risk_description": None,
                "score": None,
                "level": None,
                "budget_impact": None,
                "mitigation_strategies": [],
                "basis": "Not assessed: %s was loaded from a source that "
                         "records matches, not finances, so there is no "
                         "budget for the fee to be a share of."
                         % (team_data.get("name") or "this club"),
            }

        total_investment = self._calculate_total_package(
            4,  # Assume 4-year contract
            self._calculate_base_wage(player_data, team_data),
            self._market_value(player_data),
        )

        budget_percentage = (total_investment / team_data["budget"]) * 100

        if budget_percentage < 30:
            risk_level = "Low"
            risk_description = "Comfortable within budget parameters"
        elif budget_percentage < 50:
            risk_level = "Moderate"
            risk_description = "Significant but manageable investment"
        elif budget_percentage < 70:
            risk_level = "High"
            risk_description = "Major financial commitment"
        else:
            risk_level = "Very High"
            risk_description = "Risky - dominates transfer budget"

        # Expose a numeric score derived from budget impact (capped at 100),
        # so financial risk contributes to the overall risk average and renders consistently.
        risk_score = min(round(budget_percentage, 1), 100)

        return {
            "risk_level": risk_level,
            "risk_description": risk_description,
            "score": risk_score,
            "level": risk_level,
            "budget_impact": f"{budget_percentage:.1f}% of available budget",
            "mitigation_strategies": (
                [
                    "Structure payments over multiple years",
                    "Include performance-based add-ons",
                    "Negotiate sell-on clause for future profit",
                ]
                if risk_level in ["High", "Very High"]
                else []
            ),
            "basis": (
                "A four-year package of %s against a declared budget of %s."
                % (self._fmt_money(total_investment),
                   self._fmt_money(team_data["budget"]))
            ),
        }

    def generate_comparison_analysis(self, player_data: Dict, team_data: Dict,
                                     org_ids=None, cache=None) -> Dict:
        """Generate comparison with current squad and league peers"""
        position = player_data["position"]

        # Compare with current squad
        squad_comparison = self._compare_with_squad(player_data, team_data, org_ids)

        # Compare with league peers
        league_comparison = self._compare_with_league_peers(
            player_data, team_data, org_ids, cache)

        # Historical comparison
        historical_comparison = self._historical_performance_comparison(player_data)

        return {
            "squad_comparison": squad_comparison,
            "league_comparison": league_comparison,
            "historical_comparison": historical_comparison,
            "upgrade_assessment": self._assess_upgrade_potential(
                squad_comparison, league_comparison
            ),
        }

    def _compare_with_squad(self, player_data: Dict, team_data: Dict, org_ids=None) -> Dict:
        """Compare the player against the target club's actual squad.

        This is the comparison that gives a signing its meaning: does he improve
        on what the club already has? Falls back to same-position peers across
        the database when the club has no squad yet, which is all this could do
        before squad membership existed.
        """
        position = player_data.get("position") or ""
        name = player_data.get("name") or ""
        player_idx = self._index_value(player_data, "value")
        if player_idx is None:
            # Read as 0 this made every indexless player "-100%" against the
            # squad and "Squad depth": a verdict about a player Kumü has not
            # rated. Same move as _no_market_analysis - the shape, no figures,
            # and the reason.
            return {
                "current_options": [],
                "performance_improvement_pct": None,
                "performance_improvement": "n/a",
                "immediate_impact": "Not assessed",
                "position_upgrade": None,
                "basis": self.NO_INDEX_COMPARISON,
            }
        player_idx = float(player_idx)
        team_id = team_data.get("id")

        rows = []
        if team_id:
            rows = self._query_db(
                """
                SELECT p.name, p.current_team, p.performance_index
                FROM squad_memberships m
                JOIN players p ON p.id = m.player_id
                WHERE m.team_id = :team_id AND p.position = :position
                  AND m.left_at IS NULL
                  AND m.left_at IS NULL
                  AND p.name <> :name AND (p.performance_index->>'value') IS NOT NULL
                  AND m.organization_id IN :org_ids
                ORDER BY (p.performance_index->>'value')::float DESC
                LIMIT 5
                """,
                {"team_id": int(team_id), "position": position, "name": name},
                org_ids,
            )

        basis = f"vs {position}s already in the squad"
        if not rows:
            # Players around the positional median, not the top five: ranking a
            # signing against the best in the world made almost everyone look
            # like a downgrade, which is not a neutral comparison group.
            rows = self._query_db(
                """
                WITH stats AS (
                    SELECT PERCENTILE_CONT(0.5) WITHIN GROUP (
                        ORDER BY (performance_index->>'value')::float
                    ) AS median_index
                    FROM players
                    WHERE position = :position AND (performance_index->>'value') IS NOT NULL
                      AND organization_id IN :org_ids
                )
                SELECT p.name, p.current_team, p.performance_index
                FROM players p, stats
                WHERE p.position = :position AND p.name <> :name
                  AND (p.performance_index->>'value') IS NOT NULL
                  AND p.organization_id IN :org_ids
                ORDER BY ABS(
                    (p.performance_index->>'value')::float - stats.median_index
                ) ASC
                LIMIT 5
                """,
                {"position": position, "name": name},
                org_ids,
            )
            basis = f"vs typical {position}s in the database (no squad set for this club)"

        peers = []
        for r in rows:
            pi = r[2] if isinstance(r[2], dict) else {}
            if pi.get("value") is not None:
                peers.append({"name": r[0], "team": r[1], "performance_index": pi["value"]})

        if not peers:
            return {
                "current_options": [],
                "performance_improvement_pct": None,
                "performance_improvement": "n/a",
                "immediate_impact": "No comparable players available",
                "position_upgrade": False,
                "basis": "no comparison group found",
            }

        avg_peer = float(np.mean([p["performance_index"] for p in peers]))
        improvement = ((player_idx - avg_peer) / avg_peer) * 100 if avg_peer else 0.0

        return {
            "current_options": peers,
            "performance_improvement_pct": round(improvement, 1),
            "performance_improvement": f"{improvement:+.1f}%",
            "immediate_impact": (
                "Likely starter" if improvement > 10
                else "Rotation option" if improvement > 0
                else "Squad depth"
            ),
            "position_upgrade": improvement > 15,
            "basis": f"{basis} ({len(peers)} compared)",
        }

    def _compare_with_league_peers(self, player_data: Dict, team_data: Dict,
                                   org_ids=None, cache=None) -> Dict:
        """Where the player sits among the same-position players Kumü holds.

        It was called `league_percentile`, printed under "League Standing"
        and labelled "League Percentile", and the query it comes from has no
        league filter in it - the third place the same mistake was made.
        The honest sentence was already sitting beside it: "Ranks ~4 of 8
        STs in database".

        `league_percentile` stays in the payload beside the new key so an
        older client keeps working, and carries the same number: the figure
        was never wrong, only its name.
        """
        position = player_data.get("position") or ""
        player_idx = self._index_value(player_data, "value")
        if player_idx is None:
            # As 0 this ranked the player below every peer: "0th percentile",
            # "Mid-tier", last of N - a standing nobody measured.
            return {
                "positional_percentile": None,
                "league_percentile": None,  # nombre antiguo, misma cifra
                "peer_count": None,
                "vs_top_performers": "Not assessed",
                "statistical_rank": "n/a",
                "elite_potential": None,
                "basis": self.NO_INDEX_COMPARISON,
            }
        player_idx = float(player_idx)

        values = self._index_peers(position, org_ids, cache)

        if len(values) < 5:
            return {
                "positional_percentile": None,
                "league_percentile": None,  # nombre antiguo, misma cifra
                "peer_count": len(values),
                "vs_top_performers": "Insufficient peer data",
                "statistical_rank": "n/a",
                "elite_potential": False,
                "basis": ("Not assessed: %d same-position player%s in the "
                          "database, and a ranking needs 5."
                          % (len(values), "" if len(values) == 1 else "s")),
            }

        below = sum(1 for v in values if v < player_idx)
        percentile = int(round((below / len(values)) * 100))
        rank = max(1, int(round(len(values) * (100 - percentile) / 100)))

        return {
            "positional_percentile": percentile,
            "league_percentile": percentile,  # nombre antiguo, misma cifra
            "peer_count": len(values),
            "basis": ("Ranked against the %d same-position players Kumü "
                      "holds, across every organisation this report may "
                      "read. Not a league table." % len(values)),
            "vs_top_performers": (
                "Top tier" if percentile >= 80
                else "Upper mid-tier" if percentile >= 60 else "Mid-tier"
            ),
            "statistical_rank": f"Ranks ~{rank} of {len(values)} {position}s in database",  # noqa: E501
            "elite_potential": percentile >= 75,
        }

    def _historical_performance_comparison(self, player_data: Dict) -> Dict:
        """Compare current form with historical performance"""
        history = player_data.get("performance_history", [])

        if len(history) < 20:
            return {"analysis": "Insufficient historical data"}

        # Calculate performance trends
        recent_avg = np.mean([h.get("rating", 0) for h in history[-10:]])
        historical_avg = np.mean([h.get("rating", 0) for h in history])
        peak_performance = max([h.get("rating", 0) for h in history])

        if historical_avg == 0 or peak_performance == 0:
            return {"analysis": "Insufficient rating data"}

        return {
            "recent_vs_historical": f"{((recent_avg - historical_avg) / historical_avg * 100):+.1f}%",
            "current_vs_peak": f"{((recent_avg - peak_performance) / peak_performance * 100):.1f}%",
            "form_assessment": (
                "Excellent form"
                if recent_avg > historical_avg * 1.1
                else "Good form" if recent_avg > historical_avg else "Below average form"
            ),
            "consistency_trend": "Improving" if recent_avg > historical_avg else "Declining",
        }

    NO_INDEX_COMPARISON = (
        "Not assessed: this player has no performance index to compare. An "
        "index needs three appearances; supply more matches and this "
        "comparison starts working."
    )

    def _assess_upgrade_potential(self, squad_comparison: Dict, league_comparison: Dict) -> str:
        """Assess overall upgrade potential"""
        if (squad_comparison.get("performance_improvement_pct") is None
                and league_comparison.get("positional_percentile") is None
                and squad_comparison.get("basis") == self.NO_INDEX_COMPARISON):
            # "Lateral move" was the else branch, so an unrated player got it.
            return "Not assessed: no performance index to compare."
        if squad_comparison["position_upgrade"] and league_comparison["elite_potential"]:
            return "Significant upgrade - would transform position"
        elif squad_comparison["position_upgrade"]:
            return "Clear upgrade - would improve squad quality"
        elif (squad_comparison.get("performance_improvement_pct") or 0) > 5:
            return "Marginal upgrade - adds depth and competition"
        else:
            return "Lateral move - consider only if replacing departing player"

    def generate_risk_assessment(self, player_data: Dict, team_data: Dict) -> Dict:
        """Generate comprehensive risk assessment"""

        risk_factors = {
            "performance_risk": self._assess_performance_risk(player_data),
            "injury_risk": self._assess_injury_risk(player_data),
            "adaptation_risk": self._assess_adaptation_risk(player_data, team_data),
            "financial_risk": self._assess_financial_risk(player_data, team_data),
            "age_related_risk": self._assess_age_risk(player_data),
        }

        # Normalize each sub-risk to expose uniform "score" and "level" keys.
        # Sub-assessments historically used inconsistent key names
        # (e.g. injury_risk -> risk_score/risk_level, financial_risk -> risk_level only),
        # which broke consumers expecting score/level and excluded them from the average.
        #
        # The default is None, not 0. A sub-risk that reports neither key is
        # one Kumü has nothing to say about, and zero is the one answer that
        # would quietly improve the overall figure.
        for rf in risk_factors.values():
            if "score" not in rf:
                rf["score"] = rf.get("risk_score")
            if "level" not in rf:
                rf["level"] = rf.get("risk_level") or (
                    self._categorize_risk(rf["score"])
                    if rf["score"] is not None else None
                )

        # Average only the sub-risks that were actually assessed.
        #
        # A sub-risk with no inputs now reports None rather than zero, and
        # np.mean over a list holding a None raises. Substituting zero would
        # have been worse than the crash: it is the same error this whole pass
        # is about, one level up — an absence counted as "no risk here", which
        # drags the overall figure down and makes a player look safer the less
        # Kumü knows about him.
        scored = [
            rf["score"] for rf in risk_factors.values()
            if isinstance(rf.get("score"), (int, float)) and not isinstance(rf.get("score"), bool)
        ]
        total_risk_score = float(np.mean(scored)) if scored else None
        assessed = [
            name for name, rf in risk_factors.items()
            if isinstance(rf.get("score"), (int, float)) and not isinstance(rf.get("score"), bool)
        ]

        return {
            "overall_risk_level": (
                self._categorize_risk(total_risk_score) if total_risk_score is not None else None
            ),
            "risk_score": total_risk_score,
            "risk_factors": risk_factors,
            "risk_basis": (
                f"Averaged over {len(assessed)} of {len(risk_factors)} risks: "
                + ", ".join(n.replace("_", " ") for n in assessed)
                if assessed else "No risk could be assessed from this source."
            ),
            "mitigation_plan": self._create_risk_mitigation_plan(risk_factors),
            "decision_impact": (
                self._assess_decision_impact(total_risk_score)
                if total_risk_score is not None
                else "Not enough data to weigh risk against the decision."
            ),
        }

    def _assess_performance_risk(self, player_data: Dict) -> Dict:
        """Assess performance-related risks"""
        volatility = self._index_value(player_data, "volatility")
        trend = self._index_value(player_data, "trend")
        if volatility is None or trend is None:
            return {
                "score": None,
                "level": None,
                "factors": [],
                "basis": "No performance risk: volatility and trend come from "
                         "the index, and this player has none. An index needs "
                         "three appearances.",
            }

        risk_score = volatility * 50  # High volatility increases risk

        if trend < 0:
            risk_score += 20

        return {
            "score": risk_score,
            "level": self._categorize_risk(risk_score),
            "factors": [
                f"Performance volatility: {volatility:.2f}",
                f"Recent trend: {trend:+.1f}%",
            ],
        }

    def _assess_adaptation_risk(self, player_data: Dict, team_data: Dict) -> Dict:
        """Assess adaptation and integration risks"""
        risk_score = 0
        factors = []
        unknowns = []

        # `players` has no league column. This read `player_data.get(
        # "current_league")`, which was therefore None for every player in
        # the database, and compared it to the club's league, which never
        # is - so every report scored +25 and listed "Moving to new league",
        # including a player assessed for the club he already plays for.
        # K. Jelacic came out at 60% adaptation risk moving to Brisbane
        # Roar, where he plays. A term that is the same for everyone
        # carries no information, and this one was also false.
        #
        # The endpoint now supplies the league from the player's open squad
        # spell, the same record `player_market` reads. Where there is none,
        # the factor is not scored and the absence is stated.
        # Each unknown names the FACTOR it cost, not just the missing field.
        # "Not counted, because his nationality is not recorded" printed under
        # a figure of 25%, and a reader attaches "not counted" to the number
        # above it: the card said both that adaptation was 25% and that it
        # had not been counted.
        origen = player_data.get("current_league")
        if origen is None:
            unknowns.append("a league change (the league he plays in now is "
                            "not recorded)")
        elif origen != team_data.get("league"):
            risk_score += 25
            factors.append("Moving to new league")

        nacionalidad = player_data.get("nationality")
        if nacionalidad is None:
            unknowns.append("an international move (his nationality is not "
                            "recorded)")
        elif nacionalidad != team_data.get("country"):
            risk_score += 15
            factors.append("International transfer")

        # Playing style change. Adaptation cost from the real gap between the
        # player's output and what the club's style demands, instead of a flat
        # +20 for everyone - which is what the `else` branch here still did
        # whenever a club declared no style, so the figure the comment was
        # written to remove survived underneath it for every such club.
        #
        # The gap is also only computable from figures the source carries.
        # `merge_metrics` supplies a stand-in for whatever it does not, and
        # pressing was being read off 1.5 tackles plus 1.5 interceptions -
        # Kumü's constants - for every player whose feed omits them.
        rellenos = player_data.get("metrics_filled") or {}

        def medido(categoria: str, clave: str) -> bool:
            return clave not in set(rellenos.get(categoria) or ())

        style = team_data.get("playing_style") or {}
        adapt_metrics = player_data.get("metrics", {})
        gaps = []
        possession = style.get("possession")
        pressing = style.get("pressing_intensity")
        if possession is None and pressing is None:
            unknowns.append("style fit (this club declares no playing style)")
        if possession is not None:
            if medido("passing", "completion_rate"):
                completion = adapt_metrics.get("passing", {}).get("completion_rate") or 0
                gaps.append(max(0.0, possession - min(completion / 0.85, 1.0)))
            else:
                unknowns.append("keeping the ball (this source carries no "
                                "pass completion)")
        if pressing is not None:
            if (medido("defensive", "tackles_per_90")
                    and medido("defensive", "interceptions_per_90")):
                defensive = adapt_metrics.get("defensive", {})
                actions = (defensive.get("tackles_per_90") or 0) + (
                    defensive.get("interceptions_per_90") or 0
                )
                gaps.append(max(0.0, pressing - min(actions / 4.0, 1.0)))
            else:
                # Named exactly. "No tackles or interceptions" was printed for
                # a player whose tackles the same report had just ranked.
                faltan = [n for n, k in (("tackles", "tackles_per_90"),
                                         ("interceptions", "interceptions_per_90"))
                          if not medido("defensive", k)]
                unknowns.append("pressing (this source carries no %s)"
                                % " or ".join(faltan))
        if gaps:
            risk_score += round(float(np.mean(gaps)) * 40)

        # Nothing scored at all is not a risk of zero. The aggregate above
        # already counts a risk as unassessed and says so ("Averaged over 4 of
        # 5 risks"), so this says it the same way the others do.
        if not factors and not gaps:
            return {
                "score": None,
                "level": None,
                "factors": [],
                "adaptation_period": None,
                "basis": "Not assessed: %s." % self._listar(unknowns),
            }

        return {
            "score": risk_score,
            "level": self._categorize_risk(risk_score),
            "factors": factors,
            "adaptation_period": "3-6 months" if risk_score > 40 else "1-3 months",
            "basis": (
                "Not scored here: %s. The figure covers only what could be."
                % self._listar(unknowns)
                if unknowns else None
            ),
        }

    def _assess_age_risk(self, player_data: Dict) -> Dict:
        """Assess age-related risks, or decline to when there is no age.

        This called _age(), which substituted the pipeline's old stand-in 26 where the source
        carries nothing. Twenty-six falls in the 23-28 band, so every player
        without an age came back "Prime age - minimal age risk", scored 10,
        and that 10 went into the overall risk average. The report said on
        its own masthead that age is not carried and that no age-dependent
        judgement is made, and then made one, three sections further down,
        on the same page.

        It is the one sub-risk that still invented its input. Injury risk
        already declines the same way and says why; the normalizer above
        reads a None score, and the average counts only the sub-risks that
        were assessed. All of that machinery was built and this function
        walked past it.
        """
        if not self._has_age(player_data):
            return {
                "score": None,
                "level": None,
                "factors": [],
                "basis": (
                    "Not assessed: this source carries no age for this player. "
                    "Supply a birth date and a career-stage risk appears."
                ),
            }

        age = self._age(player_data)

        if age < 23:
            risk_score = 20
            factors = ["Young player - development uncertainty"]
        elif age < 28:
            risk_score = 10
            factors = ["Prime age - minimal age risk"]
        elif age < 31:
            risk_score = 30
            factors = ["Approaching 30 - limited resale value"]
        else:
            risk_score = 50
            factors = ["Over 30 - physical decline risk", "No resale value"]

        return {"score": risk_score, "level": self._categorize_risk(risk_score), "factors": factors}

    def _categorize_risk(self, risk_score: float) -> str:
        """Categorize risk level based on score"""
        if risk_score < 20:
            return "Low"
        elif risk_score < 40:
            return "Moderate"
        elif risk_score < 60:
            return "High"
        else:
            return "Very High"

    def _create_risk_mitigation_plan(self, risk_factors: Dict) -> List[str]:
        """Create risk mitigation strategies"""
        mitigation_strategies = []

        for risk_type, risk_data in risk_factors.items():
            if risk_data.get("level") in ["High", "Very High"]:
                if risk_type == "injury_risk":
                    mitigation_strategies.extend(
                        [
                            "Comprehensive medical examination",
                            "Customized training program",
                            "Load management protocol",
                        ]
                    )
                elif risk_type == "adaptation_risk":
                    mitigation_strategies.extend(
                        [
                            "Assign integration mentor",
                            "Language support if needed",
                            "Gradual tactical integration",
                        ]
                    )
                elif risk_type == "financial_risk":
                    mitigation_strategies.extend(
                        [
                            "Performance-based payment structure",
                            "Sell-on clause negotiation",
                            "Wage structure optimization",
                        ]
                    )

        # C31: set() gave a different ordering on every run, so the same report
        # listed its mitigations in a different order each time.
        return list(dict.fromkeys(mitigation_strategies))

    def _assess_decision_impact(self, risk_score: float) -> str:
        """Assess how risk should impact decision"""
        if risk_score < 30:
            return "Low risk - proceed with confidence"
        elif risk_score < 50:
            return "Moderate risk - proceed with appropriate safeguards"
        elif risk_score < 70:
            return "High risk - proceed only with significant mitigation measures"
        else:
            return "Very high risk - consider alternative targets"

    def generate_negotiation_strategy(
        self, player_data: Dict, team_data: Dict, market_analysis: Dict
    ) -> Dict:
        """Generate detailed negotiation strategy"""
        if not self._can_price(player_data):
            return self._no_negotiation_strategy()

        # Determine negotiation position strength
        position_strength = self._assess_negotiation_position(player_data, team_data)

        # Set negotiation parameters
        opening_offer = self._calculate_opening_offer(
            player_data, market_analysis, position_strength
        )

        # Identify key negotiation points
        negotiation_points = self._identify_negotiation_points(player_data, team_data)

        # Create negotiation timeline
        timeline = self._create_negotiation_timeline(player_data)

        offer_strategy = self._build_offer_strategy(
            player_data, team_data, opening_offer
        )

        return {
            "negotiation_position": position_strength,
            "offer_strategy": offer_strategy,
            "key_negotiation_points": negotiation_points,
            "leverage_factors": self._identify_leverage_factors(player_data, team_data),
            "timeline": timeline,
            "tactics": self._recommend_negotiation_tactics(position_strength),
            "contingency_plans": self._create_contingency_plans(player_data),
        }

    # The four facts that decide who holds the cards in a transfer. Kumü
    # carries none of them today: they arrive with a client's own data or a
    # contracts feed.
    NEGOTIATION_INPUTS = (
        "contract_expires_months", "wants_move", "club_needs_sale", "alternative_targets",
    )

    def _assess_negotiation_position(self, player_data: Dict, team_data: Dict) -> Dict:
        """How strong the buyer's hand is — or that it cannot be judged.

        This returned exactly 50 for every player in the database, every time,
        and called it "Weak".

        Two faults produced that. The scale only went up: four factors could
        add to the base of 50 and nothing could subtract, so 50 was the floor
        rather than the middle, and the threshold ">50" then labelled the floor
        "Weak". And all four factors read fields Kumü does not carry — contract
        length, whether the player wants to move, whether the selling club
        needs the money, whether the buyer has alternatives — each with a
        default that awards no bonus. A constant was being presented as an
        assessment, and it set every opening offer in the product at 0.95x
        value because "Weak" selects that multiplier.

        Now: absent every input, the position is not assessed and says so.
        Present, the scale runs both ways, because a long contract and a seller
        under no pressure genuinely weaken a buyer.
        """
        present = [
            k for k in self.NEGOTIATION_INPUTS
            if player_data.get(k) is not None or team_data.get(k) is not None
        ]
        if not present:
            return {
                "strength": None,
                "score": None,
                "factors": [],
                "basis": (
                    "Not assessed: this source carries no contract length, no "
                    "indication the player wants to move, and no alternative "
                    "targets. Supply any of them and a position appears."
                ),
            }

        strength_score = 50
        factors = []

        meses = player_data.get("contract_expires_months")
        if isinstance(meses, (int, float)):
            if meses < 12:
                strength_score += 20
                factors.append("Player in final year of contract")
            elif meses < 24:
                strength_score += 10
                factors.append("Contract expiring soon")
            elif meses >= 36:
                # Tied down for three more years: the seller can simply say no.
                strength_score -= 15
                factors.append("Three or more years left on the contract")

        if player_data.get("wants_move"):
            strength_score += 15
            factors.append("Player wants transfer")

        alternativas = team_data.get("alternative_targets")
        if isinstance(alternativas, list):
            if len(alternativas) > 2:
                strength_score += 10
                factors.append("Multiple alternative targets available")
            elif not alternativas:
                strength_score -= 10
                factors.append("No alternative target identified")

        if player_data.get("club_needs_sale") is True:
            strength_score += 15
            factors.append("Selling club needs funds")
        elif player_data.get("club_needs_sale") is False:
            strength_score -= 10
            factors.append("Selling club under no pressure to sell")

        strength_score = max(0, min(100, strength_score))
        return {
            # 50 is the middle of a two-sided scale, so it reads Balanced. It
            # used to read Weak, which made the one value the function could
            # return sound like a finding.
            "strength": (
                "Strong" if strength_score > 65
                else "Balanced" if strength_score >= 40
                else "Weak"
            ),
            "score": strength_score,
            "factors": factors,
            "basis": "Assessed from " + ", ".join(
                k.replace("_", " ") for k in present
            ) + ".",
        }

    # DECIDED: how far above a player's assessed value a club should be
    # willing to go when another club is bidding. Declared, not measured —
    # Kumu has no observed auctions to fit it to.
    COMPETITIVE_ALLOWANCE = 0.15

    def _build_offer_strategy(
        self, player_data: Dict, team_data: Dict, opening_offer: float
    ) -> Dict:
        """Opening, target and ceiling — three prices that mean three things.

        This used to be opening, opening x 1.25 and opening x 1.35, labelled
        "maximum offer" and "walk-away price". Two faults.

        The first is that a maximum offer and a walk-away price are the same
        quantity seen from either side: if the most you will pay is 86, then 86
        is where you leave. Giving them different multipliers invented a seven
        million dead zone where a buyer would neither bid nor walk.

        The second is worse. The ceiling was a multiple of the OPENING, and the
        opening falls as your negotiating position strengthens — so the
        stronger your hand, the less the player was apparently worth to you. A
        club with leverage ended up with a ceiling at 1.01x his value and a
        club without one at 1.28x. Leverage should let a buyer pay less, not
        change what the player is worth to them.

        So the opening stays tactical and the ceiling becomes economic: the
        assessed value plus a declared allowance for being outbid. The target
        sits between them, which is where these actually settle.
        """
        value = self._market_value(player_data)
        if not isinstance(value, (int, float)) or value <= 0:
            return {
                "opening_offer": opening_offer,
                "target_offer": None,
                "maximum_offer": None,
                "walk_away_price": None,
                "basis": (
                    "No ceiling: this player has no assessed value to anchor one to."
                ),
                "payment_structure": self._recommend_payment_structure(opening_offer, team_data),
            }

        ceiling = value * (1 + self.COMPETITIVE_ALLOWANCE)
        # An opening above the ceiling would be incoherent; it cannot happen
        # with the current multipliers, but the ceiling is the binding number
        # and should be the one that holds if they ever change.
        opening = min(opening_offer, ceiling)
        target = (opening + ceiling) / 2

        return {
            "opening_offer": opening,
            "target_offer": target,
            "maximum_offer": ceiling,
            # Same number by definition. Kept so nothing downstream breaks, and
            # so the report can say plainly that they are one price.
            "walk_away_price": ceiling,
            "basis": (
                f"Ceiling is the assessed value plus a declared "
                f"{int(self.COMPETITIVE_ALLOWANCE * 100)}% allowance for competing bids. "
                f"It is also the walk-away: above it the signing stops being worth making."
            ),
            "payment_structure": self._recommend_payment_structure(opening, team_data),
        }

    def _calculate_opening_offer(
        self, player_data: Dict, market_analysis: Dict, position_strength: Dict
    ) -> float:
        """Calculate strategic opening offer"""
        market_value = self._market_value(player_data)

        # Base on negotiation strength. An unassessed position opens at the
        # balanced multiplier rather than at the one reserved for a weak hand:
        # not knowing who holds the cards is not the same as knowing you do
        # not, and the old code quietly treated it as the latter for every
        # player in the database.
        fuerza = position_strength.get("strength")
        if fuerza == "Strong":
            multiplier = 0.75
        elif fuerza == "Weak":
            multiplier = 0.95
        else:  # "Balanced", or not assessed
            multiplier = 0.85

        # Adjust for market conditions. Subscripted directly until now, which
        # a player with no market analysis - value_assessment is None there -
        # would have taken down with a TypeError.
        etiqueta = ((market_analysis or {}).get("value_assessment")
                    or {}).get("assessment")
        if etiqueta == "Priced above peers":
            multiplier *= 0.9
        elif etiqueta == "Priced below peers":
            multiplier *= 1.1

        return market_value * multiplier

    def _identify_negotiation_points(self, player_data: Dict, team_data: Dict) -> List[Dict]:
        """Identify key points for negotiation"""
        points = []

        # Age and contract length
        if self._has_age(player_data) and self._age(player_data) < 25:
            points.append(
                {
                    "topic": "Development potential",
                    "argument": "Significant room for growth and future value",
                    "counter_argument": "Unproven at highest level",
                }
            )

        # Performance trends. No index, no trajectory to argue from.
        trend = self._index_value(player_data, "trend")
        if trend is not None and trend > 0:
            points.append(
                {
                    "topic": "Form trajectory",
                    "argument": "Improving performance trend suggests higher future value",
                    "counter_argument": "Current form may not be sustainable",
                }
            )

        # Market conditions
        points.append(
            {
                "topic": "Market alternatives",
                "argument": f"{len(team_data.get('alternative_targets', []))} alternative targets identified",
                "counter_argument": "Player offers unique qualities not found in alternatives",
            }
        )

        return points

    def _identify_leverage_factors(self, player_data: Dict, team_data: Dict) -> Dict:
        """Identify factors that provide negotiation leverage"""
        our_leverage = []
        their_leverage = []

        # Our leverage. Every test below asks whether a fact is PRESENT.
        #
        # The third one used to read "if not player_data.get(
        # 'other_interested_clubs')" - and since Kumu does not carry that
        # field, get() returned None, not-None was True, and every player
        # in the database was awarded "Limited competition for signature".
        # The absence of knowledge about rival bidders was being printed as
        # knowledge that there are none. With the other side's three tests
        # all defaulting to False, the balance came out 1-0 and the report
        # told the buying club the leverage was theirs. For everyone.
        #
        # An unanswered question is not a point in anyone's favour.
        meses = player_data.get("contract_expires_months")
        if isinstance(meses, (int, float)) and meses < 18:
            our_leverage.append("Short contract remaining")
        if team_data.get("alternative_targets"):
            our_leverage.append("Alternative options available")
        rivales = player_data.get("other_interested_clubs")
        if rivales is not None and len(rivales) == 0:
            our_leverage.append("No other clubs recorded as interested")

        # Their leverage
        if player_data.get("key_player") is True:
            their_leverage.append("Key player for selling club")
        if player_data.get("long_contract") is True:
            their_leverage.append("Long contract remaining")
        if player_data.get("multiple_suitors") is True:
            their_leverage.append("Multiple clubs interested")

        if not our_leverage and not their_leverage:
            return {
                "our_leverage": [],
                "their_leverage": [],
                "balance": None,
                "basis": (
                    "Not assessed: no contract length, no recorded rival "
                    "interest and no alternative targets. Supply any of "
                    "them and the balance appears."
                ),
            }

        return {
            "our_leverage": our_leverage,
            "their_leverage": their_leverage,
            "balance": (
                "In our favor"
                if len(our_leverage) > len(their_leverage)
                else "Balanced" if len(our_leverage) == len(their_leverage) else "In their favor"
            ),
            "basis": "Weighed over %d declared factor(s)." % (
                len(our_leverage) + len(their_leverage)
            ),
        }

    def _create_negotiation_timeline(self, player_data: Dict) -> Dict:
        """Recommended pace. Unlike the rest of this section, a default here
        is defensible: with no evidence of rival bidders, an unhurried
        schedule IS the right advice. What was not defensible was printing
        it as though it had been read off the case. The compressed branch
        has never once fired, because "multiple_suitors" is a field Kumu
        does not carry, so every report in the product shows the patient
        schedule below. It now says so.
        """
        apurados = player_data.get("multiple_suitors") is True

        if apurados:
            return {
                "urgency": "High",
                "initial_contact": "Immediately",
                "first_offer": "Within 48 hours",
                "negotiation_window": "1-2 weeks",
                "decision_deadline": "2 weeks",
                "basis": "Compressed: other clubs recorded as interested.",
            }

        return {
            "urgency": "Standard",
            "initial_contact": "Within 1 week",
            "first_offer": "Within 2 weeks",
            "negotiation_window": "2-4 weeks",
            "decision_deadline": "4-6 weeks",
            "basis": (
                "Standard pace - no rival interest recorded. Record a "
                "competing bidder and this compresses."
            ),
        }

    def _recommend_payment_structure(self, total_fee: float, team_data: Dict) -> Dict:
        """Recommend payment structure.

        Front-loading a fee is advice about cash, so it needs to know the
        club has some. Without a budget it falls through to the balanced
        structure below, which assumes nothing either way.
        """
        if self._has_budget(team_data) and team_data["budget"] > total_fee * 2:
            # Cash rich
            return {
                "structure": "Front-loaded",
                "initial_payment": 0.6,
                "installments": 2,
                "add_ons": 0.2,
            }
        else:
            # Budget conscious
            return {
                "structure": "Balanced",
                "initial_payment": 0.3,
                "installments": 4,
                "add_ons": 0.25,
            }

    def _recommend_negotiation_tactics(self, position_strength: Dict) -> List[str]:
        """Tactics that follow from the assessed position - or from its absence.

        Two things were wrong here. The middle branch tested for "Moderate",
        a label this generator never emits: the scale produces Strong /
        Balanced / Weak. So every balanced position fell through to the else
        and was handed the tactics of a weak one.

        And the else also caught the unassessed case, which is every player
        in the database today. It advised "emphasize the player's desire to
        join" about a player whose desire to move is precisely one of the
        four facts we have just finished declaring we do not have. Advice
        that assumes the answer to the open question is worse than none.

        So the unassessed branch recommends the only moves that are sound
        without leverage: find out what the leverage is, and do not bid as
        though you already knew.
        """
        fuerza = position_strength.get("strength")

        if fuerza == "Strong":
            return [
                "Open below the valuation and hold there",
                "Set a firm deadline",
                "Name the alternative targets out loud",
                "Be prepared to walk away at the ceiling",
            ]
        if fuerza == "Balanced":
            return [
                "Open at a discount neither side can call insulting",
                "Trade on structure - instalments, add-ons - before price",
                "Keep a second target warm and visible",
                "Agree the ceiling internally before the first call",
            ]
        if fuerza == "Weak":
            return [
                "Expect to pay close to the valuation",
                "Compete on project and minutes, not only on fee",
                "Offer structure that helps the selling club's books",
                "Fix the walk-away price in writing beforehand",
            ]

        # Not assessed. Each of these produces one of NEGOTIATION_INPUTS.
        return [
            "Establish contract length remaining before making an offer",
            "Find out whether the player wants the move",
            "Find out whether the selling club needs the sale",
            "Open at or below the assessed value until leverage is known",
        ]

    def _create_contingency_plans(self, player_data: Dict) -> List[Dict]:
        """Create contingency plans for negotiation scenarios"""
        return [
            {
                "scenario": "Selling club rejects initial offers",
                "action": "Activate interest in alternative target #1",
                "timeline": "Within 48 hours of rejection",
            },
            {
                "scenario": "Competing bid from rival club",
                "action": "Fast-track negotiations and improve personal terms",
                "timeline": "Immediate response required",
            },
            {
                "scenario": "Player wage demands excessive",
                "action": "Propose performance-based structure with lower base",
                "timeline": "Counter within 24 hours",
            },
        ]

    # Neutral stand-ins for metric categories a data source may not provide.
    # NO "movement" ENTRY HERE, AND THAT IS THE POINT.
    #
    # There used to be one - distance 10.0, sprints 20, speed 7.0 - added so the
    # maths downstream would not crash on an absent block. For a central
    # midfielder those constants divide by the positional reference into
    # 84 / 83 / 57, which is the athletic profile this report showed for every
    # single midfielder in the database. It was not a measurement of anyone.
    #
    # The consumers now tolerate the absence and say so on the page, so the
    # defaults are no longer load-bearing. The day a provider sends movement it
    # passes straight through and the scores become real.
    NEUTRAL_METRICS = {
        "passing": {
            "completion_rate": 0.75, "progressive_passes_per_90": 3.0,
            "key_passes_per_90": 1.5, "pass_difficulty_score": 0.6,
        },
        "shooting": {
            "shots_per_90": 1.5, "xG_per_shot": 0.12, "conversion_rate": 0.12,
            "goals_per_90": 0.2, "assists_per_90": 0.2,
        },
        "defensive": {
            "tackles_per_90": 1.5, "interceptions_per_90": 1.5, "aerial_duels_won": 0.5,
        },
    }

    @classmethod
    def merge_metrics(cls, real_metrics) -> Dict:
        """Per-category merge: keep real categories, fill missing ones with
        neutral defaults so the generator always gets a full structure. Also
        replaces None values inside real categories, since the maths downstream
        cannot handle them. Coverage reporting is what keeps this honest.
        """
        if not real_metrics or not isinstance(real_metrics, dict):
            return {k: dict(v) for k, v in cls.NEUTRAL_METRICS.items()}
        merged = {}
        for category, defaults in cls.NEUTRAL_METRICS.items():
            real_cat = real_metrics.get(category)
            if not isinstance(real_cat, dict):
                merged[category] = dict(defaults)
                continue
            merged_cat = dict(defaults)
            for key, value in real_cat.items():
                if value is not None:
                    merged_cat[key] = value
            merged[category] = merged_cat
        return merged

    @classmethod
    def filled_metrics(cls, real_metrics) -> Dict[str, List[str]]:
        """Which keys `merge_metrics` supplied, per category.

        `merge_metrics` returns a structure in which a stand-in and a
        measurement have the same shape, and every consumer downstream has
        treated them alike ever since. This is the record that tells them
        apart. It is derived from the same input by the same rules, so the
        two cannot drift: if the merge fills it, this names it.
        """
        if not real_metrics or not isinstance(real_metrics, dict):
            return {c: sorted(d) for c, d in cls.NEUTRAL_METRICS.items()}
        rellenos = {}
        for categoria, defaults in cls.NEUTRAL_METRICS.items():
            real_cat = real_metrics.get(categoria)
            if not isinstance(real_cat, dict):
                rellenos[categoria] = sorted(defaults)
                continue
            faltantes = sorted(k for k in defaults if real_cat.get(k) is None)
            if faltantes:
                rellenos[categoria] = faltantes
        return rellenos

    @classmethod
    def build_player_data(cls, player) -> Dict:
        """Adapt a DB player row into the dict shape this generator expects."""
        return {
            "id": player.id,
            "name": player.name,
            # Absence is preserved rather than filled here: the generator has
            # accessors that supply a working assumption where the maths needs
            # one, and flag it as an assumption where the reader needs to know.
            # Collapsing it to 26 at this point destroyed that distinction.
            "age": player.age,
            "position": player.position,
            "nationality": player.nationality,
            "current_team": getattr(player, "current_team", None),
            "market_value": getattr(player, "market_value", None),
            # Which of the two writers put that price there. Without it the
            # report cannot tell a figure the client measured from one Kumu
            # derived, and priced both as if somebody had observed them.
            "market_value_source": getattr(player, "market_value_source", None),
            "source": getattr(player, "source", None),
            # None when Kumü has none. A stand-in of 70 - "the typical
            # player" - defeated every `_has_index` guard below: the report
            # priced, ranked and compared a player from a number nobody
            # measured, while data_coverage beside it said the index was
            # missing.
            "performance_index": getattr(player, "performance_index", None),
            "metrics": cls.merge_metrics(getattr(player, "metrics", None)),
            # Travels beside the metrics so a stand-in can be told from a
            # measurement after the merge has made them identical.
            "metrics_filled": cls.filled_metrics(
                getattr(player, "metrics", None)),
            # Empty, not five matches rated 7.0. Those produced "Assessed on 5
            # appearances", a Very Consistent 90 and a Stable trend for a
            # player whose client sent no match at all.
            "performance_history": getattr(player, "performance_history", None) or [],
        }

    # The sections a complete report carries, named rather than counted.
    # Four tests asserted `len(report) == 9` and all four broke the day an
    # envelope key was added beside the sections - a count cannot tell a new
    # section from a new field, so it reports the wrong thing either way.
    SECTIONS = (
        "report_metadata",
        "executive_summary",
        "statistical_overview",
        "tactical_analysis",
        "physical_profile",
        "market_analysis",
        "comparison_analysis",
        "risk_assessment",
        "negotiation_strategy",
    )

    def generate_full_report(self, player_data: Dict, team_data: Dict, org_ids=None) -> Dict:
        """Generate complete scouting report"""

        # No placeholder match score.
        #
        # It defaulted to 75.0 here, one point above the RECOMMENDED
        # threshold, so any caller that did not score the player got a
        # transfer verdict manufactured from a constant - and a failed
        # calculation was indistinguishable from a genuinely good fit.
        # reports.py scores the player against the club before calling in,
        # but it wraps the matcher in a try/except and falls through here
        # when that raises; analytics_service.py never scores at all. Both
        # now reach the executive summary with no score, and it declines to
        # recommend rather than inventing one.

        # One cache for this report, created here and passed down. It holds
        # the same-position index list, which two sections ask for and which
        # used to be fetched twice. It is deliberately a local: the generator
        # is a module-level singleton shared by every request, so anything
        # cached on `self` would outlive the report and cross tenants.
        cache: Dict = {}

        # Computed once and reused: the negotiation strategy needs the same
        # market analysis the report shows, and running it twice repeated every
        # comparables query for no benefit.
        market_analysis = self.generate_market_analysis(player_data, team_data, org_ids)

        # Generate all report sections
        report = {
            "report_metadata": {
                "generated_date": datetime.now().isoformat(),
                "player_name": player_data["name"],
                "player_id": player_data["id"],
                # Who he is, for the page that leaves the building.
                "position": player_data.get("position"),
                "current_team": player_data.get("current_team"),
                "age": player_data.get("age"),
                "team_name": team_data["name"],
                "team_id": team_data["id"],
            },
            "executive_summary": self.generate_executive_summary(
                player_data, team_data, org_ids, cache),
            "statistical_overview": self.generate_statistical_overview(player_data, team_data),
            "tactical_analysis": self.generate_tactical_analysis(player_data, team_data, org_ids),
            "physical_profile": self.generate_physical_profile(player_data),
            "market_analysis": market_analysis,
            "comparison_analysis": self.generate_comparison_analysis(
                player_data, team_data, org_ids, cache),
            "risk_assessment": self.generate_risk_assessment(player_data, team_data),
            "negotiation_strategy": self.generate_negotiation_strategy(
                player_data, team_data, market_analysis
            ),
        }
        report["source_notes"] = self._source_notes(player_data, team_data)
        report["basis"] = self._basis(player_data, team_data)

        return report

    def _basis(self, player_data: Dict, team_data: Dict) -> Dict[str, Any]:
        """What this report's figures were computed against.

        Two things decided every number here and neither was written down.

        The index is a position among peers, so it means nothing without
        the population it was placed against; when that population changed
        - 307 to 335 the day the goalkeepers were loaded - every index
        already issued kept its digits and lost its meaning.

        The money has the same shape. An index becomes a fee through an
        anchor, and the day the A-League got one of its own a player went
        from €11.2M to around €900K. A report filed before that is not
        wrong about what Kumü thought; it is silent about what Kumü
        thought it against.

        Recorded here so a report read later can say which yardstick it
        used, and a reader can tell whether it is the current one.
        """
        index = player_data.get("performance_index") or {}
        seller = self._seller_anchor(player_data)
        buyer = self._buyer_anchor(team_data)

        def anchor(a):
            if not a:
                return None
            return {"market": a.get("market"), "value": a.get("value"),
                    "source": a.get("source")}

        return {
            # Who produced the numbers. Kumü has always declared what KIND a
            # figure is - measured, estimated, decided - and never who
            # measured it, so "12.2 km per 90, measured" could have come
            # from SkillCorner, from StatsBomb or from the client's own
            # spreadsheet, all three of which are in the same table.
            "provider": player_data.get("source"),
            # None for an unscaled index, and for every index written
            # before this was recorded. Both are honest; neither is zero.
            "index_reference": index.get("reference"),
            "index_scaled": bool(index.get("scaled")),
            "fee_anchor": anchor(seller),
            "value_anchor": anchor(buyer),
            "contract_version": _contract_version(),
        }

    # Metrics that only exist when the feed carries them. A position judged on
    # duels it has no record of scores low for a reason the reader deserves.
    UNRECORDED_WHEN_ABSENT = (
        ("aerial duels", ("defensive", "aerial_duels_won_per_90")),
        ("blocks", ("defensive", "blocks_per_90")),
    )

    def _source_notes(self, player_data: Dict, team_data: Dict) -> List[str]:
        """What this source does not carry, for this player and this club.

        The interface used to state four such caveats as fixed prose, printed
        on every report whatever it contained. One of them said age was not
        carried, directly above a finding that read "Age 22, outside the usual
        peak window" - the page contradicting itself because the sentence was
        written once and the finding was derived each time.

        A caveat that is always true is not a caveat; it is decoration, and a
        reader learns to skip it. These are produced from the same accessors
        the sections use, so a note appears only where the gap is real.
        """
        notes: List[str] = []

        # _has_age alone: a 26 in the column is a measured 26 now. The note
        # in _key_findings says why the sentinel check went.
        if not self._has_age(player_data):
            notes.append(
                "Age is not carried for this player, so no age-dependent "
                "judgement is made."
            )

        if not self._has_market_value(player_data) and self._can_price(player_data):
            notes.append(
                "No market value was supplied, so the figures here are "
                "estimated from performance."
            )

        if not self._has_budget(team_data):
            notes.append(
                "%s carries no budget, so nothing is expressed as a share of "
                "what the club can spend." % (team_data.get("name") or "This club")
            )

        if team_data.get("playing_style") or team_data.get("expected_index"):
            notes.append(
                "This club's playing style and expected level are declared "
                "judgements, replaced as data arrives."
            )

        metrics = player_data.get("metrics") or {}
        missing = [
            label for label, (category, metric) in self.UNRECORDED_WHEN_ABSENT
            if (metrics.get(category) or {}).get(metric) is None
        ]
        if missing:
            notes.append(
                "Roles that rely on %s score low because this source does not "
                "record them." % " or ".join(missing)
            )

        return notes


def _contract_version() -> str:
    """Imported lazily: the schema module imports this one for the position
    normaliser, so a top-level import here would be a cycle."""
    from app.schemas.ingest import CONTRACT_VERSION

    return CONTRACT_VERSION


# Example usage
if __name__ == "__main__":
    # Create sample player data
    player_data = {
        "id": "P001",
        "name": "Lucas Silva",
        "age": 23,
        "position": "CAM",
        "nationality": "Brazil",
        "current_team": "Santos FC",
        "current_league": "Serie A Brazil",
        "market_value": 25000000,
        "contract_expires_months": 18,
        "match_score": 87.5,
        "performance_index": {"value": 78.5, "trend": 2.3, "volatility": 0.15, "confidence": 0.85},
        "metrics": {
            "passing": {
                "completion_rate": 0.82,
                "progressive_passes_per_90": 4.2,
                "key_passes_per_90": 2.8,
                "pass_difficulty_score": 0.72,
            },
            "shooting": {
                "shots_per_90": 2.4,
                "xG_per_shot": 0.18,
                "conversion_rate": 0.15,
                "goals_per_90": 0.25,
                "assists_per_90": 0.35,
            },
            "movement": {
                "distance_covered_per_90": 10.5,
                "high_intensity_runs": 28,
                "average_speed": 7.2,
            },
            "defensive": {
                "tackles_per_90": 1.5,
                "interceptions_per_90": 2.1,
                "aerial_duels_won": 0.45,
            },
        },
        "performance_history": [
            {"rating": 7.2, "goals": 0, "assists": 1},
            {"rating": 7.8, "goals": 1, "assists": 0},
            {"rating": 8.1, "goals": 1, "assists": 1},
            {"rating": 7.5, "goals": 0, "assists": 0},
            {"rating": 8.3, "goals": 2, "assists": 0},
        ]
        * 4,  # Repeat for more history
        "injury_history": [{"date": "2024-03", "injury": "Hamstring strain", "days_missed": 21}],
    }

    # Create sample team data
    team_data = {
        "id": "T001",
        "name": "FC Metropolitan",
        "league": "Premier League",
        "country": "England",
        "budget": 100000000,
        "formation": "4-3-3",
        "playing_style": {
            "possession": 0.65,
            "pressing_intensity": 0.78,
            "defensive_line": "high",
            "attacking": True,
            "high_press": True,
        },
        "priority_positions": ["CAM", "RW"],
        "alternative_targets": ["P002", "P003"],
    }

    # Generate report
    generator = ScoutingReportGenerator()
    report = generator.generate_full_report(player_data, team_data)

    # Print executive summary
    print("SCOUTING REPORT - EXECUTIVE SUMMARY")
    print("=" * 60)
    print(f"Player: {player_data['name']} ({player_data['position']}, "
          f"{self._age(player_data) or 'unknown'} years)")
    print(f"Target Club: {team_data['name']}")
    print(f"Match Score: {report['executive_summary']['match_score']}%")
    print(f"\nRecommendation: {report['executive_summary']['recommendation']}")
    print(f"Action: {report['executive_summary']['action']}")
    print(f"\nKey Findings:")
    for finding in report["executive_summary"]["key_findings"]:
        print(f"  • {finding}")

    # Print statistical highlights
    print(f"\n\nSTATISTICAL HIGHLIGHTS")
    print("=" * 60)
    stats = report["statistical_overview"]
    print("Strengths:")
    for strength in stats["statistical_strengths"][:3]:
        print(f"  • {strength}")
    print("\nAreas for Development:")
    for weakness in stats["statistical_weaknesses"][:2]:
        print(f"  • {weakness}")
    print(f"\nConsistency: {stats['consistency_rating']['rating']}")
    print(f"Form: {stats['form_trajectory']['trend']}")

    # Print negotiation summary
    print(f"\n\nNEGOTIATION STRATEGY")
    print("=" * 60)
    negotiation = report["negotiation_strategy"]
    print(f"Position Strength: {negotiation['negotiation_position']['strength']}")
    print(f"Opening Offer: €{negotiation['offer_strategy']['opening_offer']/1000000:.1f}M")
    print(f"Maximum Offer: €{negotiation['offer_strategy']['maximum_offer']/1000000:.1f}M")
    print(f"Timeline: {negotiation['timeline']['negotiation_window']}")
    print("\nKey Tactics:")
    for tactic in negotiation["tactics"][:3]:
        print(f"  • {tactic}")
