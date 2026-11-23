from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.db.session import get_db
from app.services import data_access as da
from app.services.insights import build_insights, session_kpis

router = APIRouter(prefix="/sessions", tags=["sessions"])


def _info(db: Session, s) -> dict:
    ev = s.event
    return {
        "id": s.id, "session_type": s.session_type, "source": s.source, "is_demo": s.is_demo,
        "total_laps": s.total_laps,
        "event": None if ev is None else {
            "id": ev.id, "name": ev.name, "year": ev.season.year, "date": ev.event_date.isoformat() if ev.event_date else None},
        "circuit": None if ev is None else {
            "name": ev.circuit.name, "country": ev.circuit.country, "locality": ev.circuit.locality,
            "pit_loss_s": ev.circuit.pit_loss_s, "pit_loss_source": ev.circuit.pit_loss_source},
        "data_provenance": ("OpenF1 (openf1.org), stored locally" if s.source == "openf1"
                            else "User-uploaded CSV telemetry"),
    }


@router.get("/{session_id}")
def get_session(session_id: int, db: Session = Depends(get_db)) -> dict:
    s = da.get_session_or_404(db, session_id)
    out = _info(db, s)
    out["drivers"] = da.drivers_info(db, session_id)
    out["telemetry_drivers"] = da.telemetry_driver_codes(db, session_id)
    return to_py(out)


@router.get("/{session_id}/laps")
def get_laps(session_id: int, driver: str | None = None, clean_only: bool = False,
             limit: int = Query(200, ge=1, le=2000), offset: int = Query(0, ge=0),
             db: Session = Depends(get_db)) -> dict:
    df = da.laps_df(db, session_id)
    if driver:
        df = df[df["driver"] == driver.upper()]
    if clean_only:
        df = df[df["clean"]]
    total = len(df)
    page = df.iloc[offset: offset + limit].drop(columns=["date_start"])
    return to_py({"total": total, "limit": limit, "offset": offset, "items": page.to_dict("records")})


@router.get("/{session_id}/summary")
def get_summary(session_id: int, db: Session = Depends(get_db)) -> dict:
    """Dashboard payload: KPIs, leaderboard, fact-based insights. All values computed from stored laps."""
    s = da.get_session_or_404(db, session_id)
    laps = da.laps_df(db, session_id)
    if laps.empty or laps["lap_time_s"].notna().sum() == 0:
        return to_py({"session": _info(db, s), "kpis": None, "insights": [],
                      "analysis_status": "No timed laps in this session"})
    pit_loss = s.event.circuit.pit_loss_s if s.event else None
    return to_py({
        "session": _info(db, s), "kpis": session_kpis(laps),
        "insights": build_insights(laps, da.weather_df(db, session_id), pit_loss),
        "analysis_status": "Ready: lap data loaded" + (
            "; telemetry available for " + ", ".join(da.telemetry_driver_codes(db, session_id))
            if da.telemetry_driver_codes(db, session_id) else "; lap-level analysis only (no telemetry stored)"),
    })
