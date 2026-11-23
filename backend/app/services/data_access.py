"""Bridge between the relational DB / telemetry store and the pure analysis packages."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import Driver, Lap, SessionDriver, Team, TelemetryMetadata, WeatherObservation
from app.db.models import Session as SessionModel
from telemetry.align import ensure_distance
from telemetry.cleaning import clean_telemetry
from telemetry.slicing import slice_lap


class NotFound(LookupError):
    """Domain 'not found' error; the API layer maps it to HTTP 404."""


def get_session_or_404(db: Session, session_id: int) -> SessionModel:
    s = db.get(SessionModel, session_id)
    if s is None:
        raise NotFound(f"Session {session_id} not found")
    return s


def laps_df(db: Session, session_id: int) -> pd.DataFrame:
    """All laps of a session with the column names used by the telemetry/ml/strategy packages."""
    get_session_or_404(db, session_id)
    q = (select(Lap, Driver.code).join(Driver, Driver.id == Lap.driver_id).where(Lap.session_id == session_id))
    rows = db.execute(q).all()
    if not rows:
        return pd.DataFrame()
    recs = []
    for lap, code in rows:
        recs.append(dict(
            driver=code, lap_number=lap.lap_number, lap_time_s=lap.lap_time_s, s1_s=lap.sector1_s,
            s2_s=lap.sector2_s, s3_s=lap.sector3_s, stint=lap.stint, compound=lap.compound, tyre_age=lap.tyre_age,
            is_pit_in=lap.is_pit_in, is_pit_out=lap.is_pit_out, neutralised=lap.neutralised, clean=lap.is_clean,
            date_start=lap.date_start, air_temp_c=lap.air_temp_c, track_temp_c=lap.track_temp_c,
            humidity_pct=lap.humidity_pct, wind_speed_ms=lap.wind_speed_ms, rainfall=lap.rainfall,
            i1_speed=lap.i1_speed_kph, i2_speed=lap.i2_speed_kph, st_speed=lap.st_speed_kph))
    df = pd.DataFrame(recs)
    return df.sort_values(["driver", "lap_number"]).reset_index(drop=True)


def drivers_info(db: Session, session_id: int) -> list[dict]:
    q = (select(Driver.code, Driver.full_name, SessionDriver.car_number, Team.name)
         .join(SessionDriver, SessionDriver.driver_id == Driver.id)
         .outerjoin(Team, Team.id == SessionDriver.team_id)
         .where(SessionDriver.session_id == session_id).order_by(Driver.code))
    return [{"code": c, "name": n, "number": num, "team": t} for c, n, num, t in db.execute(q).all()]


def weather_df(db: Session, session_id: int) -> pd.DataFrame:
    rows = db.scalars(select(WeatherObservation).where(WeatherObservation.session_id == session_id)
                      .order_by(WeatherObservation.session_time_s)).all()
    return pd.DataFrame([{c: getattr(r, c) for c in (
        "session_time_s", "air_temp_c", "track_temp_c", "humidity_pct", "pressure_mbar", "wind_speed_ms",
        "wind_direction_deg", "rainfall")} for r in rows])


@lru_cache(maxsize=16)
def _read_parquet(path: str) -> pd.DataFrame:
    return pd.read_parquet(path)


def _telemetry_meta(db: Session, session_id: int, driver_code: str) -> TelemetryMetadata:
    drv = db.scalar(select(Driver).where(Driver.code == driver_code.upper()))
    meta = db.scalar(select(TelemetryMetadata).where(TelemetryMetadata.session_id == session_id,
                                                     TelemetryMetadata.driver_id == (drv.id if drv else -1)))
    if meta is None:
        have = db.scalars(select(Driver.code).join(TelemetryMetadata, TelemetryMetadata.driver_id == Driver.id)
                          .where(TelemetryMetadata.session_id == session_id)).all()
        raise NotFound(f"No telemetry stored for {driver_code.upper()} in session {session_id}. "
                       f"Drivers with telemetry: {', '.join(sorted(have)) or 'none'}")
    return meta


def telemetry_driver_codes(db: Session, session_id: int) -> list[str]:
    return sorted(db.scalars(select(Driver.code).join(TelemetryMetadata, TelemetryMetadata.driver_id == Driver.id)
                             .where(TelemetryMetadata.session_id == session_id)).all())


def lap_telemetry_clean(db: Session, session_id: int, driver: str, lap_number: int
                        ) -> tuple[pd.DataFrame, float, dict]:
    """Cleaned single-lap telemetry (with distance_m), the official lap time, and the cleaning report."""
    sess = get_session_or_404(db, session_id)
    meta = _telemetry_meta(db, session_id, driver)
    drv = db.scalar(select(Driver).where(Driver.code == driver.upper()))
    lap = db.scalar(select(Lap).where(Lap.session_id == session_id, Lap.driver_id == drv.id,
                                      Lap.lap_number == lap_number))
    if lap is None or lap.lap_time_s is None:
        raise NotFound(f"Lap {lap_number} of {driver.upper()} has no valid lap time in session {session_id}")
    if not Path(meta.storage_path).exists():
        raise NotFound("Telemetry file missing from storage")
    tel = _read_parquet(meta.storage_path)
    if sess.source == "csv_upload":
        raw = tel[tel["lap_number"] == lap_number].drop(columns=["lap_number"])
    else:
        try:
            raw = slice_lap(tel, pd.Timestamp(lap.date_start), lap.lap_time_s)
        except KeyError as exc:
            raise NotFound(f"No telemetry samples inside lap {lap_number} of {driver.upper()}") from exc
    clean, report = clean_telemetry(raw)
    return ensure_distance(clean), float(lap.lap_time_s), report
