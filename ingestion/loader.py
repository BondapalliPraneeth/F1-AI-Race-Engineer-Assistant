"""Normalise raw OpenF1 tables (data/sample/<session_key>) into analysis-ready DataFrames."""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

DEFAULT_ROOT = Path("data/sample")


def _read(path: Path) -> list[dict]:
    return json.loads(path.read_text(encoding="utf-8")) if path.exists() else []


def neutralisation_intervals(rc: pd.DataFrame) -> list[tuple[pd.Timestamp, pd.Timestamp, str]]:
    """Safety-car / VSC periods (start, end, kind) parsed from race-control messages."""
    if rc.empty or "message" not in rc:
        return []
    rc = rc.sort_values("date")
    out: list[tuple[pd.Timestamp, pd.Timestamp, str]] = []
    open_: dict[str, pd.Timestamp] = {}
    for _, r in rc.iterrows():
        msg = str(r["message"]).upper()
        t = r["date"]
        if "VIRTUAL SAFETY CAR DEPLOYED" in msg:
            open_["VSC"] = t
        elif "VIRTUAL SAFETY CAR ENDING" in msg and "VSC" in open_:
            out.append((open_.pop("VSC"), t, "VSC"))
        elif re.search(r"\bSAFETY CAR DEPLOYED", msg) and "VIRTUAL" not in msg:
            open_["SC"] = t
        elif "SAFETY CAR IN THIS LAP" in msg and "SC" in open_:
            out.append((open_.pop("SC"), t + pd.Timedelta(minutes=3), "SC"))  # ends after the in-lap
    return out


@dataclass
class SessionData:
    session_key: int
    meta: dict
    drivers: pd.DataFrame
    laps: pd.DataFrame
    stints: pd.DataFrame
    weather: pd.DataFrame
    pit: pd.DataFrame
    root: Path
    _tel_cache: dict[int, pd.DataFrame] = field(default_factory=dict)

    # ---- identifiers -------------------------------------------------------------------
    def code_to_number(self, code: str) -> int:
        row = self.drivers[self.drivers["code"] == code.upper()]
        if row.empty:
            raise KeyError(f"Unknown driver code {code!r}")
        return int(row.iloc[0]["driver_number"])

    def number_to_code(self, number: int) -> str:
        row = self.drivers[self.drivers["driver_number"] == number]
        return str(row.iloc[0]["code"]) if not row.empty else str(number)

    # ---- telemetry ---------------------------------------------------------------------
    def telemetry_drivers(self) -> list[int]:
        return sorted(int(p.stem.split("_")[1]) for p in self.root.glob("telemetry_*.parquet"))

    def telemetry(self, driver_number: int) -> pd.DataFrame | None:
        if driver_number not in self._tel_cache:
            p = self.root / f"telemetry_{driver_number}.parquet"
            if not p.exists():
                return None
            self._tel_cache[driver_number] = pd.read_parquet(p)
        return self._tel_cache[driver_number]

    def lap_telemetry(self, driver_number: int, lap_number: int) -> pd.DataFrame:
        """Raw samples inside one lap, with time_s measured from the lap start."""
        tel = self.telemetry(driver_number)
        if tel is None:
            raise FileNotFoundError(f"No telemetry stored for driver #{driver_number} in this session")
        lap = self.laps[(self.laps["driver_number"] == driver_number) & (self.laps["lap_number"] == lap_number)]
        if lap.empty or pd.isna(lap.iloc[0]["lap_time_s"]):
            raise KeyError(f"Lap {lap_number} of driver #{driver_number} has no valid lap time")
        from telemetry.slicing import slice_lap
        try:
            return slice_lap(tel, lap.iloc[0]["date_start"], float(lap.iloc[0]["lap_time_s"]))
        except KeyError as exc:
            raise KeyError(f"No telemetry samples inside lap {lap_number} of driver #{driver_number}") from exc

def load_session(session_key: int, root: str | Path = DEFAULT_ROOT) -> SessionData:
    d = Path(root) / str(session_key)
    if not (d / "meta.json").exists():
        raise FileNotFoundError(f"No stored session {session_key} under {root}")
    meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))

    drivers = pd.DataFrame(_read(d / "drivers.json"))
    drivers = drivers.rename(columns={"name_acronym": "code", "team_name": "team"})[
        ["driver_number", "code", "full_name", "team", "team_colour"]
    ].drop_duplicates("driver_number")

    laps = pd.DataFrame(_read(d / "laps.json"))
    laps = laps.rename(columns={"lap_duration": "lap_time_s", "duration_sector_1": "s1_s",
                                "duration_sector_2": "s2_s", "duration_sector_3": "s3_s",
                                "is_pit_out_lap": "is_pit_out"})
    laps["date_start"] = pd.to_datetime(laps["date_start"], utc=True, format="ISO8601")
    laps["is_pit_out"] = laps["is_pit_out"].fillna(False).astype(bool)

    stints = pd.DataFrame(_read(d / "stints.json"))
    pit = pd.DataFrame(_read(d / "pit.json"))
    weather = pd.DataFrame(_read(d / "weather.json"))
    if not weather.empty:
        weather["date"] = pd.to_datetime(weather["date"], utc=True, format="ISO8601")
        weather = weather.sort_values("date")
    rc = pd.DataFrame(_read(d / "race_control.json"))
    if not rc.empty:
        rc["date"] = pd.to_datetime(rc["date"], utc=True, format="ISO8601")

    laps = _attach_stints(laps, stints)
    laps["is_pit_in"] = False
    if not pit.empty:
        key = set(zip(pit["driver_number"], pit["lap_number"]))
        laps["is_pit_in"] = [(a, b) in key for a, b in zip(laps["driver_number"], laps["lap_number"])]
    laps = _attach_weather(laps, weather)
    laps["neutralised"] = _flag_neutralised(laps, rc)
    laps["driver"] = laps["driver_number"].map(dict(zip(drivers["driver_number"], drivers["code"])))
    laps["clean"] = (
        laps["lap_time_s"].notna() & (laps["lap_number"] > 1) & ~laps["is_pit_in"] & ~laps["is_pit_out"]
        & ~laps["neutralised"]
    )
    laps = laps.sort_values(["driver_number", "lap_number"]).reset_index(drop=True)
    return SessionData(int(meta["session_key"]), meta, drivers, laps, stints, weather, pit, d)


def _attach_stints(laps: pd.DataFrame, stints: pd.DataFrame) -> pd.DataFrame:
    laps = laps.copy()
    laps["stint"] = np.nan
    laps["compound"] = None
    laps["tyre_age"] = np.nan
    if stints.empty:
        return laps
    for s in stints.itertuples():
        m = (laps["driver_number"] == s.driver_number) & laps["lap_number"].between(s.lap_start, s.lap_end)
        laps.loc[m, "stint"] = s.stint_number
        laps.loc[m, "compound"] = s.compound
        laps.loc[m, "tyre_age"] = (laps.loc[m, "lap_number"] - s.lap_start) + (s.tyre_age_at_start or 0)
    return laps


def _attach_weather(laps: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    cols = {"air_temperature": "air_temp_c", "track_temperature": "track_temp_c", "humidity": "humidity_pct",
            "wind_speed": "wind_speed_ms", "rainfall": "rainfall"}
    if weather.empty:
        for c in cols.values():
            laps[c] = np.nan
        return laps
    w = weather[["date", *cols]].rename(columns=cols)
    known = laps[laps["date_start"].notna()].sort_values("date_start")
    unknown = laps[laps["date_start"].isna()]  # provider omits the start time for some laps; weather left missing
    merged = pd.merge_asof(known, w, left_on="date_start", right_on="date", direction="nearest",
                           tolerance=pd.Timedelta("10min")).drop(columns=["date"])
    for c in cols.values():
        unknown = unknown.assign(**{c: np.nan})
    return pd.concat([merged, unknown], ignore_index=True)


def _flag_neutralised(laps: pd.DataFrame, rc: pd.DataFrame) -> pd.Series:
    flags = pd.Series(False, index=laps.index)
    if rc.empty:
        return flags
    ends = laps["date_start"] + pd.to_timedelta(laps["lap_time_s"].fillna(120), unit="s")
    for start, end, _kind in neutralisation_intervals(rc):
        flags |= (laps["date_start"] < end) & (ends > start)
    return flags
