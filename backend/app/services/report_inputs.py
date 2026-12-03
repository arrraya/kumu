"""The one place a scouting report's inputs are assembled.

Two call sites built these dicts for the same generator: the single-player
endpoint and the batch analytics route. They drifted, and by the time anyone
counted, the batch route was missing seven things the endpoint had - the
match score, both market anchors, the club's declared needs, its measured
style, and the player's current league, without which the adaptation risk
scores a move abroad for everyone including a player assessed for his own
club.

The drift was already visible in that file. Somebody noticed the budget
being flattened to zero there, fixed it, and wrote a paragraph about how
"the same conversion in two files with one of them fixed" had already cost
this project an axis and a benchmark - and did not look at the other six.
That is the argument for this module rather than for a seventh correction:
a comment cannot keep two builders in step, and one builder needs no
keeping.
"""
import logging
from typing import Any, Dict, Optional, Tuple

logger = logging.getLogger(__name__)


def build_report_inputs(
    db, player, team, org_ids: Optional[list] = None, generator=None,
) -> Tuple[Dict[str, Any], Dict[str, Any]]:
    """Everything the generator needs about one player and one club."""
    # Imported here, as the endpoint did, so this module stays safe to
    # import from anywhere in the service layer.
    from app.core import markets
    from app.services.player_team_matcher import PlayerTeamMatcher
    from app.services.scouting_report_generator import ScoutingReportGenerator

    generator = generator or ScoutingReportGenerator()
    player_data = generator.build_player_data(player)

    # Score this player against this club before generating the report.
    # Without it the generator fell back to a hardcoded 75, so the
    # recommendation was decided by a constant and could contradict the
    # player's own percentile.
    try:
        fit = PlayerTeamMatcher().calculate_fit_score(db, player.id, team.id, org_ids)
        if isinstance(fit.get("overall_score"), (int, float)):
            player_data["match_score"] = float(fit["overall_score"])
            player_data["match_breakdown"] = fit.get("breakdown", {})
            # How much of that score the matcher could actually read. A
            # component with nothing to work from leaves the average rather
            # than contributing a guess, so the share is worth carrying to
            # the page beside the figure itself.
            player_data["match_weight_assessed"] = fit.get("weight_assessed")
            player_data["match_components_missing"] = fit.get("components_missing") or []
    except Exception as exc:  # noqa: BLE001 - the report is still worth producing
        logger.warning("Match scoring failed for player %s: %s", player.id, exc)

    team_data = {
        "id": team.id,
        "name": team.name,
        "league": getattr(team, "league", None),
        "country": getattr(team, "country", None),
        # None, not 0. `or 0` turned "Kumu has never seen this club's
        # finances" into "this club has no money", and zero is a number the
        # report will happily divide by and reason about. The generator's
        # guards read absence, so the honest value has to reach them.
        "budget": getattr(team, "budget", None),
        "formation": getattr(team, "formation", None),
        "playing_style": getattr(team, "playing_style", None) or {},
        # Declared positional needs. The tactical section can say whether the
        # club actually wants a player in this role, instead of only whether
        # the formation happens to contain the label.
        "requirements": getattr(team, "requirements", None) or {},
        # Measured style travels alongside the curated one so the report can
        # declare both; the fit still uses the curated profile.
        "spatial_profile": getattr(team, "spatial_profile", None) or {},
    }

    # The fee is priced on the market the player leaves, the value he
    # produces on the buyer's. Measured anchors where a league has enough
    # client data, curation where it does not.
    #
    # Where he plays now is read from his open squad spell: `players` has no
    # league column, so the adaptation risk asked for one and got None for
    # every player in the database - scoring a league change on all of them,
    # including a player assessed for his own club.
    origen = markets.player_origin(db, player.id)
    player_data["current_league"] = (origen or {}).get("league")
    player_data["market_anchor"] = markets.anchor_for(
        markets.player_market(db, player.id), db)
    team_data["market_anchor"] = markets.anchor_for(
        markets.market_of(team.league, team.country), db)

    return player_data, team_data
