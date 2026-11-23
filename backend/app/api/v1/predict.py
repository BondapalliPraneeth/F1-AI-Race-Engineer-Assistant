from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.core.limiter import EXPENSIVE, limiter
from app.db.session import get_db
from app.services import data_access as da
from ml.predict import ModelUnavailable, model_info, predict_next_lap

router = APIRouter(prefix="/predict", tags=["prediction"])


class PredictRequest(BaseModel):
    session_id: int
    driver: str = Field(min_length=1, max_length=8)
    lap: int = Field(ge=2)


@router.get("/model-info")
def get_model_info() -> dict:
    """Training data, validation method, real cross-validated metrics, SHAP importance and limitations."""
    try:
        return to_py(model_info())
    except ModelUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc


@router.post("/next-lap")
@limiter.limit(EXPENSIVE)
def post_next_lap(request: Request, body: PredictRequest, db: Session = Depends(get_db)) -> dict:
    laps = da.laps_df(db, body.session_id)
    if laps.empty:
        raise da.NotFound("No laps for session")
    try:
        return to_py(predict_next_lap(laps, body.driver, body.lap))
    except ModelUnavailable as exc:
        raise HTTPException(503, str(exc)) from exc
