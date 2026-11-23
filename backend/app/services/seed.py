"""Load stored OpenF1 sessions (data/sample/*) into the relational database. Idempotent."""
from __future__ import annotations

import logging
from pathlib import Path

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Circuit, Driver, Event, Lap, Season, SessionDriver, Team, TelemetryMetadata, TyreStint, WeatherObservation,
)
from app.db.models import Session as SessionModel
from ingestion.loader import load_session
from strategy.pit_loss import measure_pit_loss

log = logging.getLogger(__name__)


def _nn(v):  # NaN/NaT/numpy -> plain python or None
    if v is None or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT:
        return None
    if isinstance(v, np.generic):
        return v.item()
    return v


def seed_session(db: Session, session_key: int, root: str | Path = "data/sample") -> int | None:
    """Insert one stored session. Returns the new session id, or None if it already exists."""
    if db.scalar(select(SessionModel.id).where(SessionModel.source == "openf1",
                                               SessionModel.external_id == str(session_key))):
        return None
    sd = load_session(session_key, root)
    m = sd.meta

    season = db.scalar(select(Season).where(Season.year == m["year"])) or Season(year=m["year"])
    db.add(season)
    circuit = db.scalar(select(Circuit).where(Circuit.name == m["circuit_short_name"]))
    if circuit is None:
        circuit = Circuit(name=m["circuit_short_name"], country=m["country_name"], locality=m["location"])
        db.add(circuit)
    db.flush()
    pl = measure_pit_loss(sd.laps)
    if pl["median_s"] is not None:
        circuit.pit_loss_s, circuit.pit_loss_source = pl["median_s"], f"measured:{pl['n_used']}_stops"

    round_no = int(m["meeting_key"])  # provider meeting key keeps events unique and ordered by time
    event = db.scalar(select(Event).where(Event.season_id == season.id, Event.round_number == round_no))
    if event is None:
        event = Event(season_id=season.id, circuit_id=circuit.id, round_number=round_no,
                      name=f"{m['country_name']} Grand Prix", event_date=pd.Timestamp(m["date_start"]).date())
        db.add(event)
        db.flush()

    total_laps = int(sd.laps["lap_number"].max())
    sess = SessionModel(event_id=event.id, session_type="R" if m["session_name"] == "Race" else m["session_name"][:20],
                        source="openf1", external_id=str(session_key), total_laps=total_laps, is_demo=False)  # real OpenF1 data, not synthetic
    db.add(sess)
    db.flush()

    code_to_id: dict[str, int] = {}
    num_to_id: dict[int, int] = {}
    for r in sd.drivers.itertuples():
        drv = db.scalar(select(Driver).where(Driver.code == r.code)) or Driver(code=r.code, full_name=r.full_name)
        db.add(drv)
        team = db.scalar(select(Team).where(Team.name == r.team)) if r.team else None
        if r.team and team is None:
            team = Team(name=r.team)
            db.add(team)
        db.flush()
        db.add(SessionDriver(session_id=sess.id, driver_id=drv.id, team_id=team.id if team else None,
                             car_number=str(r.driver_number)))
        code_to_id[r.code] = drv.id
        num_to_id[int(r.driver_number)] = drv.id

    lap_rows = []
    for r in sd.laps.itertuples():
        did = num_to_id.get(int(r.driver_number))
        if did is None:
            continue
        lap_rows.append(dict(
            session_id=sess.id, driver_id=did, lap_number=int(r.lap_number),
            lap_time_s=_nn(r.lap_time_s), sector1_s=_nn(r.s1_s), sector2_s=_nn(r.s2_s), sector3_s=_nn(r.s3_s),
            stint=_nn(r.stint), compound=_nn(r.compound), tyre_age=_nn(r.tyre_age),
            is_pit_in=bool(r.is_pit_in), is_pit_out=bool(r.is_pit_out), neutralised=bool(r.neutralised),
            is_clean=bool(r.clean), date_start=_nn(r.date_start),
            air_temp_c=_nn(r.air_temp_c), track_temp_c=_nn(r.track_temp_c), humidity_pct=_nn(r.humidity_pct),
            wind_speed_ms=_nn(r.wind_speed_ms),
            rainfall=None if pd.isna(r.rainfall) else bool(r.rainfall),
            i1_speed_kph=_nn(r.i1_speed), i2_speed_kph=_nn(r.i2_speed), st_speed_kph=_nn(r.st_speed),
        ))
    for row in lap_rows:  # ints from float stint/tyre_age
        for k in ("stint", "tyre_age"):
            if row[k] is not None:
                row[k] = int(row[k])
    db.bulk_insert_mappings(Lap, lap_rows)

    for s in sd.stints.itertuples():
        did = num_to_id.get(int(s.driver_number))
        if did:
            db.add(TyreStint(session_id=sess.id, driver_id=did, stint_number=int(s.stint_number),
                             compound=s.compound, start_lap=int(s.lap_start), end_lap=int(s.lap_end),
                             start_tyre_age=_nn(s.tyre_age_at_start)))
    if not sd.weather.empty:
        t0 = sd.weather["date"].min()
        for w in sd.weather.itertuples():
            db.add(WeatherObservation(
                session_id=sess.id, session_time_s=(w.date - t0).total_seconds(),
                air_temp_c=_nn(w.air_temperature), track_temp_c=_nn(w.track_temperature),
                humidity_pct=_nn(w.humidity), pressure_mbar=_nn(w.pressure), wind_speed_ms=_nn(w.wind_speed),
                wind_direction_deg=_nn(w.wind_direction), rainfall=bool(w.rainfall)))
    for number in sd.telemetry_drivers():
        did = num_to_id.get(number)
        if did is None:
            continue
        tel = sd.telemetry(number)
        db.add(TelemetryMetadata(
            session_id=sess.id, driver_id=did, storage_path=str((Path(root) / str(session_key) /
                                                                  f"telemetry_{number}.parquet").as_posix()),
            channels=[c for c in tel.columns if c not in ("date", "driver_number")], n_samples=len(tel),
            source="openf1"))
    db.commit()
    log.info("seeded session %s (%s) laps=%d", session_key, event.name, len(lap_rows))
    return sess.id


def seed_all(db: Session, root: str | Path = "data/sample") -> list[int]:
    ids = []
    for d in sorted(Path(root).glob("*/meta.json"), key=lambda p: p.stat().st_mtime):
        sid = seed_session(db, int(d.parent.name), root)
        if sid:
            ids.append(sid)
    if ids:
        renumber_rounds(db)
    return ids


def renumber_rounds(db: Session) -> None:
    """Replace provider meeting keys (used as temporary unique round numbers) by 1..n in date order per season."""
    from sqlalchemy import update
    for season_id in db.scalars(select(Event.season_id).distinct()).all():
        events = db.scalars(select(Event).where(Event.season_id == season_id).order_by(Event.event_date, Event.id)).all()
        for i, e in enumerate(events):  # two passes avoid unique-constraint collisions
            db.execute(update(Event).where(Event.id == e.id).values(round_number=-(i + 1)))
        for i, e in enumerate(events):
            db.execute(update(Event).where(Event.id == e.id).values(round_number=i + 1))
    db.commit()


if __name__ == "__main__":
    import sys
    from app.core.logging import configure_logging
    from app.db.session import get_sessionmaker
    configure_logging("INFO")
    with get_sessionmaker()() as s:
        print(f"seeded {len(seed_all(s, sys.argv[1] if len(sys.argv) > 1 else 'data/sample'))} sessions")
