import logging
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session
from app.db.database import get_db
from app.db import models
from app.schemas import report as report_schemas
from app.services.scouting_report_generator import ScoutingReportGenerator
from app.services.pdf_generator import PDFReportGenerator
import app.services.player_service as player_service
import app.services.team_service as team_service
from app.core import security
from app.db.tenancy import get_scoped

logger = logging.getLogger(__name__)

router = APIRouter()


def _numpy_to_native(obj):
    """Recursively convert numpy types to native Python types for JSON serialization."""
    if isinstance(obj, dict):
        return {k: _numpy_to_native(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_numpy_to_native(v) for v in obj]
    if hasattr(obj, "item"):  # numpy scalars (bool_, float64, int64, etc.)
        return obj.item()
    return obj


def _compute_data_coverage(player) -> dict:
    """Inspect which key fields are genuinely populated on the player (before
    any defaults are applied) so the frontend can show a data-coverage badge.

    A field counts as present only if it holds real data: non-None, and for
    dicts/lists/strings, non-empty. This is how we distinguish "no data" from
    a legitimate zero/empty value downstream.
    """
    def present(value) -> bool:
        if value is None:
            return False
        if isinstance(value, (dict, list, str)) and len(value) == 0:
            return False
        return True

    checks = {
        "market_value": present(getattr(player, "market_value", None))
        and (getattr(player, "market_value", 0) or 0) > 0,
        "performance_index": present(getattr(player, "performance_index", None)),
        "metrics": present(getattr(player, "metrics", None)),
        "performance_history": present(getattr(player, "performance_history", None)),
    }

    available = sum(1 for v in checks.values() if v)
    total = len(checks)
    missing = [field for field, ok in checks.items() if not ok]

    return {
        "available_fields": available,
        "total_fields": total,
        "coverage_pct": round((available / total) * 100, 1) if total else 0.0,
        "missing_fields": missing,
    }

report_generator = ScoutingReportGenerator()
pdf_generator = PDFReportGenerator()


@router.post("/generate", response_model=report_schemas.ScoutingReport)
async def generate_report(
    request: report_schemas.GenerateReportRequest,
    db: Session = Depends(get_db),
    org_ids: list = Depends(security.readable_org_ids),
    current_user=Depends(security.get_current_user),
):
    """Generate a scouting report"""
    # Get player and team data
    player = player_service.get_player(db, int(request.player_id), org_ids)
    team = team_service.get_team(db, int(request.team_id), org_ids)

    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    if not team:
        raise HTTPException(status_code=404, detail="Team not found")
    # National sides live in this table because their squads do. Nobody
    # signs a player to Belgium, and a scouting report that priced the move
    # and recommended a negotiation window would have been answering a
    # question that cannot be asked. The destination list already excluded
    # them — in the browser, which is not where a rule like this belongs.
    if (getattr(team, "team_type", None) or "club") == "national":
        raise HTTPException(
            status_code=400,
            detail=(f"{team.name} is a national side, not a transfer "
                    f"destination. Scouting reports are generated against "
                    f"clubs."),
        )

    # Convert ORM models to dicts expected by the report generator
    # Same adapter the generator exposes, so the metric defaults live in
    # one place instead of being duplicated here.
    player_data = report_generator.build_player_data(player)

    # Score this player against this club before generating the report. Without
    # it the generator fell back to a hardcoded 75, so the recommendation was
    # decided by a constant and could contradict the player's own percentile.
    try:
        from app.services.player_team_matcher import PlayerTeamMatcher

        fit = PlayerTeamMatcher().calculate_fit_score(db, player.id, team.id, org_ids)
        if isinstance(fit.get("overall_score"), (int, float)):
            player_data["match_score"] = float(fit["overall_score"])
            player_data["match_breakdown"] = fit.get("breakdown", {})
            # How much of that score the matcher could actually read. A
            # component with nothing to work from leaves the average now
            # rather than contributing a guess, so the share is worth
            # carrying to the page beside the figure itself.
            player_data["match_weight_assessed"] = fit.get("weight_assessed")
            player_data["match_components_missing"] = fit.get("components_missing") or []
    except Exception as exc:  # noqa: BLE001 - report is still worth producing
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
        # Declared positional needs. The tactical section can now say whether
        # the club actually wants a player in this role, instead of only
        # whether the formation happens to contain the label.
        "requirements": getattr(team, "requirements", None) or {},
        # Measured style travels alongside the curated one so the report can
        # declare both; the fit still uses the curated profile.
        "spatial_profile": getattr(team, "spatial_profile", None) or {},
    }

    # Generate report
    # Resolved here, where the database is at hand: the fee is priced on the
    # market the player leaves, the value he produces on the buyer's. Measured
    # anchors are used when a league has enough client data, curation if not.
    from app.core import markets

    # Where he plays now, read from his open squad spell. `players` has no
    # league column, so the adaptation risk asked for one and got None for
    # every player in the database - scoring a league change on all of them,
    # including a player assessed for his own club.
    origen = markets.player_origin(db, player.id)
    player_data["current_league"] = (origen or {}).get("league")

    player_data["market_anchor"] = markets.anchor_for(
        markets.player_market(db, player.id), db)
    team_data["market_anchor"] = markets.anchor_for(
        markets.market_of(team.league, team.country), db)

    report_data = report_generator.generate_full_report(player_data, team_data, org_ids)
    # Carried through so the PDF can draw the pitch map: the profile lives on
    # the player, not inside the generated report.
    report_data["spatial_profile"] = getattr(player, "spatial_profile", None) or {}
    report_data = _numpy_to_native(report_data)

    # Save report to database
    # Stamped with an owner: reports used to be saved with none, so every one
    # generated since tenancy was orphaned, and scoping the reads below would
    # have made them unreadable. Anonymous demo reports belong to the public
    # tenant; a signed-in client's belong to their organisation.
    owner_org = (
        current_user.organization_id if current_user
        else security.get_public_org_id(db)
    )
    db_report = models.ScoutingReport(
        player_id=request.player_id,
        team_id=request.team_id,
        match_id=request.match_id,
        report_data=report_data,
        # Stored in its own column as well as inside report_data, so a row
        # can be asked what it was computed against without parsing the
        # whole report.
        basis=report_data.get("basis"),
        organization_id=owner_org,
    )
    db.add(db_report)
    db.commit()
    db.refresh(db_report)

    # Expose the saved report's DB id so the frontend can request its PDF,
    # plus a data-coverage summary (how much of the analysis rests on real
    # data vs. neutral defaults). Computed from the player BEFORE defaults.
    if isinstance(report_data.get("report_metadata"), dict):
        report_data["report_metadata"]["report_id"] = db_report.id
        report_data["report_metadata"]["data_coverage"] = _compute_data_coverage(player)

    return report_data


@router.get("/{report_id}", response_model=report_schemas.ScoutingReport)
def get_report(
    report_id: int,
    db: Session = Depends(get_db),
    org_ids: list = Depends(security.readable_org_ids),
):
    """Get an existing scouting report"""
    report = get_scoped(db, models.ScoutingReport, report_id, org_ids)

    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    return report.report_data


@router.get("/{report_id}/pdf")
@router.post("/{report_id}/pdf")
def export_report_pdf(
    report_id: int,
    db: Session = Depends(get_db),
    org_ids: list = Depends(security.readable_org_ids),
):
    """Export a scouting report as PDF (supports both GET and POST)"""
    report = get_scoped(db, models.ScoutingReport, report_id, org_ids)

    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    # Generate PDF from report data
    pdf_buffer = pdf_generator.generate_pdf(report.report_data)

    # Get player name for filename
    player_name = report.report_data.get("report_metadata", {}).get("player_name", "report")
    filename = f"scouting_report_{player_name.replace(' ', '_')}_{report_id}.pdf"

    # Return PDF as streaming response
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )


@router.post("/{report_id}")
def export_report_pdf_short(
    report_id: int,
    db: Session = Depends(get_db),
    org_ids: list = Depends(security.readable_org_ids),
):
    """Export a scouting report as PDF via POST /api/v1/reports/{report_id}"""
    report = get_scoped(db, models.ScoutingReport, report_id, org_ids)

    if not report:
        raise HTTPException(status_code=404, detail="Report not found")

    # Generate PDF from report data
    pdf_buffer = pdf_generator.generate_pdf(report.report_data)

    # Get player name for filename
    player_name = report.report_data.get("report_metadata", {}).get("player_name", "report")
    filename = f"scouting_report_{player_name.replace(' ', '_')}_{report_id}.pdf"

    # Return PDF as streaming response
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={
            "Content-Disposition": f"attachment; filename={filename}"
        }
    )
