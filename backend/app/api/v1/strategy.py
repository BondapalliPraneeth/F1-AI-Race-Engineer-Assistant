from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.core.limiter import EXPENSIVE, limiter
from app.db.session import get_db
from app.services import data_access as da
from strategy.simulator import full_analysis

router = APIRouter(prefix="/strategy", tags=["strategy"])


class SimulateRequest(BaseModel):
    session_id: int
    total_laps: int | None = Field(default=None, ge=10, le=100)
    pit_loss_s: float | None = Field(default=None, ge=5, le=60)
    safety_car_lap: int | None = Field(default=None, ge=2)
    max_stops: int = Field(default=2, ge=1, le=2)


@router.post("/simulate")
@limiter.limit(EXPENSIVE)
def post_simulate(request: Request, body: SimulateRequest, db: Session = Depends(get_db)) -> dict:
    """Fit a pace model to the session's clean laps and rank 1- and 2-stop strategies, with sensitivities."""
    s = da.get_session_or_404(db, body.session_id)
    laps = da.laps_df(db, body.session_id)
    if laps.empty:
        raise da.NotFound("No laps for session")
    total = body.total_laps or s.total_laps or int(laps["lap_number"].max())
    circuit = s.event.circuit if s.event else None
    if body.pit_loss_s is not None:
        pit, src = body.pit_loss_s, "user input"
    elif circuit is not None and circuit.pit_loss_s:
        pit, src = circuit.pit_loss_s, circuit.pit_loss_source or "measured"
    else:
        pit, src = None, "assumption"
    return to_py(full_analysis(laps, total, pit, src, body.safety_car_lap, body.max_stops))
