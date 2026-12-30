import logging
import re
import unicodedata
from urllib.parse import quote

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


def _pdf_disposition(report_data: dict, report_id: int) -> str:
    """The download name, for any player's name.

    HTTP headers are latin-1. The name went in raw, so exporting Modrić or
    Szczęsny raised UnicodeEncodeError and answered 500 with no PDF. RFC 5987
    carries the real name in filename*, with an ASCII one for old clients.
    """
    name = (report_data.get("report_metadata") or {}).get("player_name") or "report"
    stem = re.sub(r"[^\w.-]+", "_", f"scouting_report_{name}_{report_id}").strip("_")
    plain = unicodedata.normalize("NFKD", stem).encode("ascii", "ignore").decode()
    return f"attachment; filename=\"{plain}.pdf\"; filename*=UTF-8''{quote(stem)}.pdf"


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

    # Both halves of the generator's input, assembled in one place.
    # This block and the batch analytics route each built them, and the
    # batch one had fallen seven fields behind.
    from app.services.report_inputs import build_report_inputs

    player_data, team_data = build_report_inputs(
        db, player, team, org_ids, generator=report_generator)

    report_data = report_generator.generate_full_report(player_data, team_data, org_ids)
    # Carried through so the PDF can draw the pitch map: the profile lives on
    # the player, not inside the generated report.
    report_data["spatial_profile"] = getattr(player, "spatial_profile", None) or {}
    report_data = _numpy_to_native(report_data)

    # How much of the analysis rests on real data vs. neutral defaults, read
    # from the player BEFORE defaults. Set here, before the row is built, so
    # it is part of the JSON that gets saved: it used to be added after the
    # commit, where an in-place mutation of a JSON column is not tracked, so
    # it reached this response but was never stored, and a report fetched
    # later by GET came back without it.
    if isinstance(report_data.get("report_metadata"), dict):
        report_data["report_metadata"]["data_coverage"] = _compute_data_coverage(player)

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

    # The DB id is known only after the insert, and the stored copy does not
    # need it — a caller addresses the report by that id — so it goes on the
    # response alone. data_coverage was already set above, before the save.
    if isinstance(report_data.get("report_metadata"), dict):
        report_data["report_metadata"]["report_id"] = db_report.id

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

    # Return PDF as streaming response
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": _pdf_disposition(report.report_data, report_id)}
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

    # Return PDF as streaming response
    return StreamingResponse(
        pdf_buffer,
        media_type="application/pdf",
        headers={"Content-Disposition": _pdf_disposition(report.report_data, report_id)}
    )
