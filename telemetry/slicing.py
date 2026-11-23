"""Cut one lap out of a continuous session telemetry stream."""
from __future__ import annotations

import pandas as pd


def slice_lap(tel: pd.DataFrame, date_start: pd.Timestamp, lap_time_s: float) -> pd.DataFrame:
    """Samples within [date_start, date_start + lap_time_s] with `time_s` from the lap start.

    Samples arrive at ~3.7 Hz so the first/last sample sit up to ~0.3 s inside the boundaries. The nearest
    sample is held out to the exact boundaries so the time axis spans the official lap time (otherwise
    integrated deltas disagree with timing deltas).
    """
    date_start = pd.Timestamp(date_start)
    if date_start.tzinfo is None:  # SQL backends (SQLite) drop tz; stored timestamps are UTC
        date_start = date_start.tz_localize("UTC")
    end = date_start +pd.Timedelta(seconds=float(lap_time_s))
    seg = tel[(tel["date"] >= date_start) & (tel["date"] <= end)].copy()
    if seg.empty:
        raise KeyError("No telemetry samples inside this lap")
    seg["time_s"] = (seg["date"] - date_start).dt.total_seconds()
    parts = [seg]
    if seg["time_s"].iloc[0] > 0:
        parts.insert(0, seg.iloc[[0]].assign(time_s=0.0))
    if seg["time_s"].iloc[-1] < lap_time_s:
        parts.append(seg.iloc[[-1]].assign(time_s=float(lap_time_s)))
    seg = pd.concat(parts, ignore_index=True)
    return seg.rename(columns={"speed": "speed_kph", "throttle": "throttle_pct", "brake": "brake_pct",
                               "n_gear": "gear"})
