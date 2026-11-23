"""Reference + session-level entities."""
from datetime import date, datetime

from sqlalchemy import (
    Boolean, CheckConstraint, Date, DateTime, Float, ForeignKey, Index, Integer, String,
    UniqueConstraint, func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, JsonType, TimestampMixin


class User(Base, TimestampMixin):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True)
    display_name: Mapped[str | None] = mapped_column(String(120))


class Season(Base):
    __tablename__ = "seasons"
    id: Mapped[int] = mapped_column(primary_key=True)
    year: Mapped[int] = mapped_column(Integer, unique=True)
    events: Mapped[list["Event"]] = relationship(back_populates="season")


class Circuit(Base):
    __tablename__ = "circuits"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(160), unique=True)
    country: Mapped[str | None] = mapped_column(String(80))
    locality: Mapped[str | None] = mapped_column(String(120))
    length_km: Mapped[float | None] = mapped_column(Float)
    pit_loss_s: Mapped[float | None] = mapped_column(Float)  # measured or assumed; see source
    pit_loss_source: Mapped[str | None] = mapped_column(String(40))  # "measured" | "assumption"


class Event(Base):
    __tablename__ = "events"
    __table_args__ = (UniqueConstraint("season_id", "round_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    season_id: Mapped[int] = mapped_column(ForeignKey("seasons.id", ondelete="CASCADE"), index=True)
    circuit_id: Mapped[int] = mapped_column(ForeignKey("circuits.id"), index=True)
    round_number: Mapped[int] = mapped_column(Integer)
    name: Mapped[str] = mapped_column(String(160))
    event_date: Mapped[date | None] = mapped_column(Date)
    season: Mapped[Season] = relationship(back_populates="events")
    circuit: Mapped[Circuit] = relationship()
    sessions: Mapped[list["Session"]] = relationship(back_populates="event")


class Team(Base):
    __tablename__ = "teams"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120), unique=True)


class Driver(Base):
    __tablename__ = "drivers"
    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(8), unique=True)  # e.g. three-letter abbreviation
    full_name: Mapped[str | None] = mapped_column(String(120))


class Session(Base, TimestampMixin):
    __tablename__ = "sessions"
    __table_args__ = (UniqueConstraint("event_id", "session_type"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    event_id: Mapped[int | None] = mapped_column(ForeignKey("events.id", ondelete="CASCADE"), index=True)
    session_type: Mapped[str] = mapped_column(String(20))  # R, Q, FP1..., UPLOAD
    source: Mapped[str] = mapped_column(String(30))  # fastf1 | openf1 | csv_upload | sample
    total_laps: Mapped[int | None] = mapped_column(Integer)
    is_demo: Mapped[bool] = mapped_column(Boolean, default=False)
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("users.id"), index=True)
    event: Mapped[Event | None] = relationship(back_populates="sessions")


class SessionDriver(Base):
    """Driver participation in a session (team can differ between sessions/seasons)."""
    __tablename__ = "session_drivers"
    __table_args__ = (UniqueConstraint("session_id", "driver_id"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.id"), index=True)
    car_number: Mapped[str | None] = mapped_column(String(4))
    driver: Mapped[Driver] = relationship()
    team: Mapped[Team | None] = relationship()


class Lap(Base):
    __tablename__ = "laps"
    __table_args__ = (
        UniqueConstraint("session_id", "driver_id", "lap_number"),
        Index("ix_laps_session_driver_lap", "session_id", "driver_id", "lap_number"),
        CheckConstraint("lap_number > 0", name="lap_number_positive"),
        CheckConstraint("lap_time_s IS NULL OR lap_time_s > 0", name="lap_time_positive"),
    )
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    lap_number: Mapped[int] = mapped_column(Integer)
    lap_time_s: Mapped[float | None] = mapped_column(Float)
    sector1_s: Mapped[float | None] = mapped_column(Float)
    sector2_s: Mapped[float | None] = mapped_column(Float)
    sector3_s: Mapped[float | None] = mapped_column(Float)
    stint: Mapped[int | None] = mapped_column(Integer)
    compound: Mapped[str | None] = mapped_column(String(16))
    tyre_age: Mapped[int | None] = mapped_column(Integer)
    fresh_tyre: Mapped[bool | None] = mapped_column(Boolean)
    position: Mapped[int | None] = mapped_column(Integer)
    is_pit_in: Mapped[bool] = mapped_column(Boolean, default=False)
    is_pit_out: Mapped[bool] = mapped_column(Boolean, default=False)
    track_status: Mapped[str | None] = mapped_column(String(16))
    is_accurate: Mapped[bool | None] = mapped_column(Boolean)
    lap_start_time_s: Mapped[float | None] = mapped_column(Float)


class TyreStint(Base):
    __tablename__ = "tyre_stints"
    __table_args__ = (UniqueConstraint("session_id", "driver_id", "stint_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    stint_number: Mapped[int] = mapped_column(Integer)
    compound: Mapped[str | None] = mapped_column(String(16))
    start_lap: Mapped[int] = mapped_column(Integer)
    end_lap: Mapped[int] = mapped_column(Integer)
    start_tyre_age: Mapped[int | None] = mapped_column(Integer)


class WeatherObservation(Base):
    __tablename__ = "weather_observations"
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    session_time_s: Mapped[float] = mapped_column(Float)
    air_temp_c: Mapped[float | None] = mapped_column(Float)
    track_temp_c: Mapped[float | None] = mapped_column(Float)
    humidity_pct: Mapped[float | None] = mapped_column(Float)
    pressure_mbar: Mapped[float | None] = mapped_column(Float)
    wind_speed_ms: Mapped[float | None] = mapped_column(Float)
    wind_direction_deg: Mapped[float | None] = mapped_column(Float)
    rainfall: Mapped[bool | None] = mapped_column(Boolean)


class TelemetryMetadata(Base):
    """Pointer to a Parquet file holding the high-rate arrays (not stored in rows)."""
    __tablename__ = "telemetry_metadata"
    __table_args__ = (UniqueConstraint("session_id", "driver_id", "lap_number"),)
    id: Mapped[int] = mapped_column(primary_key=True)
    session_id: Mapped[int] = mapped_column(ForeignKey("sessions.id", ondelete="CASCADE"), index=True)
    driver_id: Mapped[int] = mapped_column(ForeignKey("drivers.id"), index=True)
    lap_number: Mapped[int] = mapped_column(Integer)
    storage_path: Mapped[str] = mapped_column(String(500))
    channels: Mapped[list] = mapped_column(JsonType)
    n_samples: Mapped[int] = mapped_column(Integer)
    source: Mapped[str] = mapped_column(String(30))
    checksum_sha256: Mapped[str | None] = mapped_column(String(64))
    ingested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
