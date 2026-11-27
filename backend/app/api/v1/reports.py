import logging
from pathlib import Path

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.limiter import EXPENSIVE, limiter
from app.db.models import EngineeringReport
from app.db.session import get_db, get_sessionmaker
from app.services import data_access as da
from app.services.report import build_report_pdf

router = APIRouter(prefix="/reports", tags=["reports"])
log = logging.getLogger("apexmind.reports")


class ReportRequest(BaseModel):
    session_id: int
    title: str | None = Field(default=None, max_length=200)
    driver_a: str | None = Field(default=None, max_length=8)
    driver_b: str | None = Field(default=None, max_length=8)


def get_session_factory():
    """Overridable in tests; background generation needs its own DB session."""
    return get_sessionmaker()


def _status(r: EngineeringReport) -> str:
    """The row outlives the PDF on hosts with a temporary disk, so a missing file is reported as expired."""
    if r.status == "ready" and not (r.file_path and Path(r.file_path).exists()):
        return "expired"
    return r.status


def _out(r: EngineeringReport) -> dict:
    status = _status(r)
    return {"id": r.id, "session_id": r.session_id, "title": r.title, "status": status,
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "download_url": f"/api/v1/reports/{r.id}/download" if status == "ready" else None,
            "error": (r.parameters or {}).get("error"), "parameters": r.parameters}


def _generate(factory, report_id: int) -> None:
    db = factory()
    try:
        r = db.get(EngineeringReport, report_id)
        p = r.parameters or {}
        path = Path(get_settings().report_dir) / f"report_{report_id}.pdf"
        try:
            info = build_report_pdf(db, r.session_id, path, r.title, p.get("driver_a"), p.get("driver_b"))
            r.file_path, r.status, r.parameters = str(path), "ready", {**p, "sections": info["sections"]}
        except Exception as exc:  # report failures are recorded, not raised into the void
            log.exception("report generation failed")
            r.status, r.parameters = "failed", {**p, "error": f"{type(exc).__name__}: {exc}"}
        db.commit()
    finally:
        db.close()


@router.post("", status_code=202)
@limiter.limit(EXPENSIVE)
def create_report(request: Request, body: ReportRequest, background: BackgroundTasks, db: Session = Depends(get_db),
                  factory=Depends(get_session_factory)) -> dict:
    s = da.get_session_or_404(db, body.session_id)
    name = s.event.name if s.event else f"Session {s.id}"
    r = EngineeringReport(session_id=s.id, title=body.title or f"Engineering report: {name}", status="pending",
                          parameters={"driver_a": body.driver_a, "driver_b": body.driver_b})
    db.add(r)
    db.commit()
    background.add_task(_generate, factory, r.id)
    return _out(r)


@router.get("")
def list_reports(session_id: int | None = None, db: Session = Depends(get_db)) -> dict:
    q = select(EngineeringReport).order_by(EngineeringReport.id.desc()).limit(100)
    if session_id:
        q = q.where(EngineeringReport.session_id == session_id)
    return {"items": [_out(r) for r in db.scalars(q).all()]}


@router.get("/{report_id}")
def get_report(report_id: int, db: Session = Depends(get_db)) -> dict:
    r = db.get(EngineeringReport, report_id)
    if r is None:
        raise da.NotFound(f"Report {report_id} not found")
    return _out(r)


@router.get("/{report_id}/download")
def download(report_id: int, db: Session = Depends(get_db)):
    r = db.get(EngineeringReport, report_id)
    if r is None:
        raise da.NotFound(f"Report {report_id} not found")
    status = _status(r)
    if status == "expired":
        raise HTTPException(410, "The PDF file is no longer on the server. Generate the report again.")
    if status != "ready":
        raise HTTPException(409, f"Report is {status}")
    return FileResponse(r.file_path, media_type="application/pdf", filename=f"apexmind_report_{r.id}.pdf")
