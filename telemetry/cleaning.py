"""Validation + cleaning of a single-lap telemetry table (uploaded CSV or stored session data)."""
from __future__ import annotations

import numpy as np
import pandas as pd

from telemetry.schema import CANONICAL, OPTIONAL_XY, TelemetryValidationError, resolve_columns

MIN_ROWS = 20
MAX_ROWS = 200_000
LIMITS = {"speed_kph": (0.0, 450.0), "throttle_pct": (0.0, 100.0), "brake_pct": (0.0, 100.0),
          "rpm": (0.0, 20_000.0), "gear": (0, 8)}
MAX_MISSING_FRACTION = 0.2
MAX_INTERP_SAMPLES = 5  # never invent more than ~1.3 s of data at 3.7 Hz


def _to_seconds(series: pd.Series) -> pd.Series:
    """Numeric seconds, 'HH:MM:SS.fff' timedeltas or ISO datetimes -> seconds from first sample."""
    num = pd.to_numeric(series, errors="coerce")
    if num.notna().mean() > 0.9:
        return num
    td = pd.to_timedelta(series, errors="coerce")
    if td.notna().mean() > 0.9:
        return td.dt.total_seconds()
    dt = pd.to_datetime(series, errors="coerce", utc=True, format="mixed")
    if dt.notna().mean() > 0.9:
        return (dt - dt.dropna().iloc[0]).dt.total_seconds()
    return pd.Series(np.nan, index=series.index)


def clean_telemetry(raw: pd.DataFrame) -> tuple[pd.DataFrame, dict]:
    """Return (clean canonical DataFrame, report). Raises TelemetryValidationError on unusable input."""
    issues: list[str] = []
    warnings: list[str] = []
    if raw is None or raw.empty:
        raise TelemetryValidationError(["File contains no rows"])
    if len(raw) > MAX_ROWS:
        raise TelemetryValidationError([f"Too many rows ({len(raw)} > {MAX_ROWS})"])

    mapping = resolve_columns(list(raw.columns))
    df = raw.rename(columns=mapping)[[c for c in raw.rename(columns=mapping).columns
                                       if c in CANONICAL + OPTIONAL_XY]].copy()
    if "speed_kph" not in df:
        issues.append("Missing required speed channel (accepted headers: Speed, speed_kph, Speed [km/h])")
    if "time_s" not in df and "distance_m" not in df:
        issues.append("Need a Time or Distance column")
    if issues:
        raise TelemetryValidationError(issues)

    if "time_s" in df:
        df["time_s"] = _to_seconds(df["time_s"])
    for col in df.columns:
        if col != "time_s":
            df[col] = pd.to_numeric(df[col], errors="coerce")

    rows_in = len(df)
    axis = "time_s" if "time_s" in df else "distance_m"
    if df[axis].isna().mean() > MAX_MISSING_FRACTION:
        raise TelemetryValidationError([f"{axis} is missing/unparseable in more than 20% of rows"])
    df = df.dropna(subset=[axis]).sort_values(axis)
    n_dupe = int(df[axis].duplicated().sum())
    if n_dupe:
        warnings.append(f"Removed {n_dupe} duplicate {axis} rows")
        df = df.drop_duplicates(axis, keep="first")
    if axis == "time_s":
        df["time_s"] = df["time_s"] - df["time_s"].iloc[0]

    # Scale normalisation (documented): throttle/brake given as 0-1 fractions become percentages.
    for ch in ("throttle_pct", "brake_pct"):
        if ch in df and df[ch].dropna().max() <= 1.0 and df[ch].dropna().max() > 0 and not df[ch].dropna().isin([0, 1]).all():
            df[ch] = df[ch] * 100.0
            warnings.append(f"{ch} looked like a 0-1 fraction and was scaled to percent")
        elif ch in df and df[ch].dropna().isin([0, 1]).all():
            df[ch] = df[ch] * 100.0
            warnings.append(f"{ch} is boolean; mapped to 0/100 percent")

    out_of_range: dict[str, int] = {}
    for ch, (lo, hi) in LIMITS.items():
        if ch in df:
            bad = df[ch].notna() & ((df[ch] < lo) | (df[ch] > hi))
            if bad.any():
                out_of_range[ch] = int(bad.sum())
                df.loc[bad, ch] = np.nan

    missing = {c: float(df[c].isna().mean()) for c in df.columns if df[c].isna().any()}
    too_missing = [c for c, f in missing.items() if f > MAX_MISSING_FRACTION and c in ("speed_kph", axis)]
    if too_missing:
        raise TelemetryValidationError([f"{c}: {missing[c]:.0%} missing after validation" for c in too_missing])

    interpolated: dict[str, int] = {}
    for c in [c for c in df.columns if c not in ("time_s", "distance_m") and df[c].isna().any()]:
        before = int(df[c].isna().sum())
        if c in ("gear", "drs", "brake_pct"):
            df[c] = df[c].ffill(limit=MAX_INTERP_SAMPLES)
        else:
            df[c] = df[c].interpolate(method="linear", limit=MAX_INTERP_SAMPLES, limit_area="inside")
        interpolated[c] = before - int(df[c].isna().sum())
    df = df.dropna(subset=["speed_kph"]).reset_index(drop=True)

    if len(df) < MIN_ROWS:
        raise TelemetryValidationError([f"Only {len(df)} usable rows (minimum {MIN_ROWS})"])
    if axis == "time_s" and df["time_s"].iloc[-1] < 20:
        raise TelemetryValidationError(["Lap shorter than 20 seconds - not a full lap"])
    if "distance_m" in df and not df["distance_m"].is_monotonic_increasing:
        warnings.append("distance_m is not monotonic; it was recomputed from speed")
        df = df.drop(columns=["distance_m"])

    report = {
        "rows_in": rows_in, "rows_out": len(df), "recognised_columns": mapping,
        "channels": [c for c in CANONICAL if c in df],
        "out_of_range_set_missing": out_of_range, "interpolated_cells": interpolated,
        "warnings": warnings,
    }
    return df, report
