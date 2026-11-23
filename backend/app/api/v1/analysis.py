from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.core.limiter import EXPENSIVE, limiter
from app.db.session import get_db
from app.services import data_access as da
from telemetry.compare import compare_laps
from telemetry.driver import driver_profile
from telemetry.laps import compare_drivers, sector_delta, tyre_degradation

router = APIRouter(prefix="/analysis", tags=["analysis"])


class LapRef(BaseModel):
    session_id: int
    driver: str = Field(min_length=1, max_length=8)
    lap: int = Field(ge=1)


class CompareLapsRequest(BaseModel):
    a: LapRef
    b: LapRef


class CompareDriversRequest(BaseModel):
    session_id: int
    driver_a: str = Field(min_length=1, max_length=8)
    driver_b: str = Field(min_length=1, max_length=8)
    include_telemetry: bool = True


@router.post("/compare-laps")
@limiter.limit(EXPENSIVE)
def post_compare_laps(request: Request, body: CompareLapsRequest, db: Session = Depends(get_db)) -> dict:
    """Distance-aligned comparison of any two laps (sample or uploaded sessions)."""
    ta, time_a, _ = da.lap_telemetry_clean(db, body.a.session_id, body.a.driver, body.a.lap)
    tb, time_b, _ = da.lap_telemetry_clean(db, body.b.session_id, body.b.driver, body.b.lap)
    label = lambda r: f"{r.driver.upper()} L{r.lap}"  # noqa: E731
    result = compare_laps(ta, tb, label(body.a), label(body.b), time_a, time_b)
    if body.a.session_id == body.b.session_id:
        laps = da.laps_df(db, body.a.session_id)
        try:
            result["sector_delta"] = sector_delta(laps, body.a.driver, body.a.lap, body.b.driver, body.b.lap)
        except KeyError:
            result["sector_delta"] = None
    return to_py(result)


@router.post("/compare-drivers")
@limiter.limit(EXPENSIVE)
def post_compare_drivers(request: Request, body: CompareDriversRequest, db: Session = Depends(get_db)) -> dict:
    laps = da.laps_df(db, body.session_id)
    try:
        out = compare_drivers(laps, body.driver_a, body.driver_b)
    except KeyError as exc:
        raise da.NotFound(str(exc)) from exc
    out["telemetry"] = None
    if body.include_telemetry:
        try:
            fa, fb = out["a"]["fastest_lap_number"], out["b"]["fastest_lap_number"]
            ta, time_a, _ = da.lap_telemetry_clean(db, body.session_id, body.driver_a, fa)
            tb, time_b, _ = da.lap_telemetry_clean(db, body.session_id, body.driver_b, fb)
            out["telemetry"] = {"fastest_laps": compare_laps(ta, tb, body.driver_a.upper(), body.driver_b.upper(),
                                                              time_a, time_b), "profiles": {}}
            for code in (body.driver_a, body.driver_b):
                clean_laps = laps[(laps["driver"] == code.upper()) & laps["clean"]].sort_values("lap_time_s")
                frames = []
                for n in clean_laps["lap_number"].head(10):
                    try:
                        frames.append(da.lap_telemetry_clean(db, body.session_id, code, int(n))[0])
                    except (da.NotFound, ValueError):
                        continue
                    if len(frames) >= 6:
                        break
                out["telemetry"]["profiles"][code.upper()] = driver_profile(frames) if len(frames) >= 3 else None
        except da.NotFound as exc:
            out["telemetry_unavailable_reason"] = str(exc)
    return to_py(out)


@router.get("/tyre-degradation")
def get_tyre_degradation(session_id: int, driver: str | None = None, db: Session = Depends(get_db)) -> dict:
    laps = da.laps_df(db, session_id)
    if laps.empty:
        raise HTTPException(404, "No laps for session")
    stints = tyre_degradation(laps, driver)
    return to_py({"session_id": session_id, "stints": stints,
                  "method": "Per-stint least-squares slope of clean lap time vs tyre age. Includes fuel-burn "
                            "benefit (cars lighten ~1.5-1.8 kg/lap is an assumption NOT applied here), so slopes "
                            "understate pure tyre wear."})
