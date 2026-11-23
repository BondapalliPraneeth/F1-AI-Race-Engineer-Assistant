from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Request, UploadFile
from sqlalchemy.orm import Session

from app.api.serialize import to_py
from app.core.config import get_settings
from app.core.limiter import EXPENSIVE, limiter
from app.db.session import get_db
from app.services import data_access as da
from app.services.upload import ingest_upload
from telemetry.compare import braking_zones, detect_corners
from telemetry.align import resample_to_distance

router = APIRouter(prefix="/telemetry", tags=["telemetry"])


@router.post("/upload", status_code=201)
@limiter.limit(EXPENSIVE)
async def upload_telemetry(request: Request, file: UploadFile = File(...), label: str = Form("UPL"),
                           db: Session = Depends(get_db)) -> dict:
    """Upload a lap (or multi-lap) telemetry CSV. Validated, cleaned and stored as a private session."""
    limit = get_settings().max_upload_mb * 1024 * 1024
    chunks, size = [], 0
    while chunk := await file.read(1024 * 1024):
        size += len(chunk)
        if size > limit:
            raise HTTPException(status_code=413, detail=f"File exceeds {get_settings().max_upload_mb} MB limit")
        chunks.append(chunk)
    return to_py(ingest_upload(db, b"".join(chunks), label, file.filename or ""))


@router.get("/{session_id}")
def get_lap_telemetry(session_id: int, driver: str, lap: int = Query(..., ge=1), step_m: float = Query(10.0, ge=1, le=50),
                      db: Session = Depends(get_db)) -> dict:
    """Cleaned telemetry for one lap, resampled on a distance grid, with detected corners and braking zones."""
    clean, lap_time, report = da.lap_telemetry_clean(db, session_id, driver, lap)
    grid = resample_to_distance(clean, step_m)
    ch = [c for c in ("speed_kph", "throttle_pct", "brake_pct", "rpm", "gear", "drs", "x", "y") if c in grid]
    return to_py({
        "session_id": session_id, "driver": driver.upper(), "lap": lap, "lap_time_s": lap_time,
        "lap_length_m": float(grid["distance_m"].iloc[-1]),
        "distance_m": grid["distance_m"].round(1), "time_s": grid["time_s"].round(3),
        "channels": {c: grid[c].round(2) for c in ch},
        "corners": detect_corners(grid),
        "braking_zones": [z.__dict__ for z in braking_zones(grid)],
        "cleaning_report": report,
        "distance_note": "Distance is integrated from speed (not a GPS odometer); accuracy ~1-2% of lap length.",
    })
