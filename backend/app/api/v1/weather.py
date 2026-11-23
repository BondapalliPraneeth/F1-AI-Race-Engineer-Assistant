from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.db.session import get_db
from app.services import data_access as da
from strategy.weather import weather_sensitivity, weather_summary, wet_dry_effect

router = APIRouter(prefix="/weather", tags=["weather"])


@router.get("/{session_id}")
def get_weather(session_id: int, db: Session = Depends(get_db)) -> dict:
    """Observed weather (never synthesised) plus empirical sensitivity estimates from the session's laps."""
    da.get_session_or_404(db, session_id)
    w = da.weather_df(db, session_id)
    laps = da.laps_df(db, session_id)
    step = max(1, len(w) // 200)
    series = w.iloc[::step].to_dict("list") if not w.empty else {}
    return to_py({
        "session_id": session_id, "summary": weather_summary(w), "series": series,
        "sensitivity": weather_sensitivity(laps) if not laps.empty else {"available": False},
        "wet_vs_dry": wet_dry_effect(laps) if not laps.empty else {"available": False},
        "source_note": "Observations come from the data provider; humidity/wind/track temperature may be missing "
                       "for some sessions, in which case they are reported as unavailable.",
    })
