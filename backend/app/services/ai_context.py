"""Adapter giving the pure `ai` package access to one stored session through the data-access layer."""
from __future__ import annotations

from sqlalchemy.orm import Session

from app.services import data_access as da


class SessionContext:
    def __init__(self, db: Session, session_id: int):
        self.db, self.session_id = db, session_id
        self.session = da.get_session_or_404(db, session_id)
        self._laps = None
        self._weather = None

    def laps(self):
        if self._laps is None:
            self._laps = da.laps_df(self.db, self.session_id)
        return self._laps

    def weather(self):
        if self._weather is None:
            self._weather = da.weather_df(self.db, self.session_id)
        return self._weather

    def lap_telemetry(self, driver: str, lap: int):
        df, lap_time, _ = da.lap_telemetry_clean(self.db, self.session_id, driver, lap)
        return df, lap_time

    def pit_loss(self):
        c = self.session.event.circuit if self.session.event else None
        return (c.pit_loss_s, c.pit_loss_source) if c is not None and c.pit_loss_s else (None, None)

    def total_laps(self) -> int:
        return self.session.total_laps or int(self.laps()["lap_number"].max())

    def driver_codes(self) -> list[str]:
        return [d["code"] for d in da.drivers_info(self.db, self.session_id)]

    def driver_names(self) -> dict[str, str]:
        return {d["code"]: d["name"] for d in da.drivers_info(self.db, self.session_id)}
