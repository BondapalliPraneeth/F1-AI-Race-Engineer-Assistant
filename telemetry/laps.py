"""Lap-time statistics, sector deltas and driver-vs-driver comparison from lap tables."""
from __future__ import annotations

import numpy as np
import pandas as pd


def format_lap_time(seconds: float | None) -> str:
    if seconds is None or pd.isna(seconds):
        return "-"
    m, s = divmod(float(seconds), 60)
    return f"{int(m)}:{s:06.3f}"


def lap_summary(laps: pd.DataFrame, driver: str) -> dict:
    """Fastest / average / sector statistics for one driver. Uses only `clean` laps for averages."""
    d = laps[laps["driver"] == driver.upper()]
    if d.empty:
        raise KeyError(f"No laps for driver {driver}")
    timed = d[d["lap_time_s"].notna() & (d["lap_number"] > 1)]
    clean = d[d["clean"]]
    if timed.empty:
        raise ValueError(f"Driver {driver} has no timed laps")
    fast = timed.loc[timed["lap_time_s"].idxmin()]
    sec_best = {k: _min(timed[f"{k}_s"]) for k in ("s1", "s2", "s3")}
    theo = sum(v for v in sec_best.values() if v is not None) if all(v is not None for v in sec_best.values()) else None
    return {
        "driver": driver.upper(),
        "laps_total": int(len(d)), "laps_timed": int(len(timed)), "laps_clean": int(len(clean)),
        "fastest_lap_number": int(fast["lap_number"]), "fastest_lap_s": round(float(fast["lap_time_s"]), 3),
        "fastest_lap_compound": fast.get("compound"),
        "average_clean_lap_s": round(float(clean["lap_time_s"].mean()), 3) if len(clean) else None,
        "median_clean_lap_s": round(float(clean["lap_time_s"].median()), 3) if len(clean) else None,
        "clean_lap_std_s": round(float(clean["lap_time_s"].std()), 3) if len(clean) > 1 else None,
        "best_sectors_s": sec_best,
        "average_clean_sectors_s": {k: round(float(clean[f"{k}_s"].mean()), 3) if len(clean) else None
                                    for k in ("s1", "s2", "s3")},
        "theoretical_best_s": round(theo, 3) if theo is not None else None,
    }


def _min(s: pd.Series) -> float | None:
    s = s.dropna()
    return round(float(s.min()), 3) if len(s) else None


def sector_delta(laps: pd.DataFrame, driver_a: str, lap_a: int, driver_b: str, lap_b: int) -> dict:
    """Sector-by-sector A - B (positive = A slower)."""
    def row(drv: str, lap: int) -> pd.Series:
        r = laps[(laps["driver"] == drv.upper()) & (laps["lap_number"] == lap)]
        if r.empty:
            raise KeyError(f"Lap {lap} not found for {drv}")
        return r.iloc[0]

    ra, rb = row(driver_a, lap_a), row(driver_b, lap_b)
    out: dict = {"a": {"driver": driver_a.upper(), "lap": lap_a}, "b": {"driver": driver_b.upper(), "lap": lap_b}}
    missing = []
    for k in ("s1", "s2", "s3"):
        va, vb = ra.get(f"{k}_s"), rb.get(f"{k}_s")
        if pd.isna(va) or pd.isna(vb):
            missing.append(k)
            out[k] = None
        else:
            out[k] = {"a_s": round(float(va), 3), "b_s": round(float(vb), 3), "delta_s": round(float(va - vb), 3)}
    if not (pd.isna(ra["lap_time_s"]) or pd.isna(rb["lap_time_s"])):
        out["lap"] = {"a_s": round(float(ra["lap_time_s"]), 3), "b_s": round(float(rb["lap_time_s"]), 3),
                      "delta_s": round(float(ra["lap_time_s"] - rb["lap_time_s"]), 3)}
    else:
        out["lap"] = None
    out["missing_sectors"] = missing
    valid = {k: out[k]["delta_s"] for k in ("s1", "s2", "s3") if out[k]}
    if valid:
        k = max(valid, key=valid.get)
        out["largest_loss_sector"] = k if valid[k] > 0 else None
    return out


def compare_drivers(laps: pd.DataFrame, driver_a: str, driver_b: str) -> dict:
    """Pace comparison from lap tables only (telemetry-based metrics live in telemetry.driver)."""
    sa, sb = lap_summary(laps, driver_a), lap_summary(laps, driver_b)
    out = {"a": sa, "b": sb,
           "fastest_lap_delta_s": round(sa["fastest_lap_s"] - sb["fastest_lap_s"], 3),
           "sector_best_delta_s": {k: _diff(sa["best_sectors_s"][k], sb["best_sectors_s"][k]) for k in ("s1", "s2", "s3")}}
    if sa["median_clean_lap_s"] and sb["median_clean_lap_s"]:
        out["median_clean_pace_delta_s"] = round(sa["median_clean_lap_s"] - sb["median_clean_lap_s"], 3)
    out["consistency_delta_s"] = _diff(sa["clean_lap_std_s"], sb["clean_lap_std_s"])
    return out


def _diff(a: float | None, b: float | None) -> float | None:
    return None if a is None or b is None else round(a - b, 3)


def tyre_degradation(laps: pd.DataFrame, driver: str | None = None, min_laps: int = 5) -> list[dict]:
    """Per-stint linear lap-time trend vs tyre age on clean laps (seconds per lap of tyre age).

    The raw slope mixes tyre wear with fuel burn-off (cars get lighter), so it understates pure tyre
    degradation; this is reported alongside, not corrected silently.
    """
    d = laps[laps["clean"] & laps["tyre_age"].notna() & laps["stint"].notna()]
    if driver:
        d = d[d["driver"] == driver.upper()]
    rows = []
    for (drv, stint), g in d.groupby(["driver", "stint"]):
        if len(g) < min_laps or g["tyre_age"].nunique() < 3:
            continue
        slope, intercept = np.polyfit(g["tyre_age"].astype(float), g["lap_time_s"].astype(float), 1)
        pred = slope * g["tyre_age"] + intercept
        ss_res = float(((g["lap_time_s"] - pred) ** 2).sum())
        ss_tot = float(((g["lap_time_s"] - g["lap_time_s"].mean()) ** 2).sum())
        rows.append({
            "driver": drv, "stint": int(stint), "compound": g["compound"].iloc[0],
            "laps_used": int(len(g)), "first_tyre_age": int(g["tyre_age"].min()), "last_tyre_age": int(g["tyre_age"].max()),
            "slope_s_per_lap": round(float(slope), 4), "intercept_s": round(float(intercept), 3),
            "r2": round(1 - ss_res / ss_tot, 3) if ss_tot > 0 else None,
        })
    return rows
