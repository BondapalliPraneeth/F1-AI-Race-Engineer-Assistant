"""Weather summary and an empirical (observational) estimate of environmental sensitivity.

The regression is *association within one session*, not a controlled experiment: track temperature
is correlated with time-in-race (fuel burn, track evolution), so the coefficient carries a standard
error and a collinearity warning rather than being presented as a causal law.
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def weather_summary(w: pd.DataFrame) -> dict:
    if w.empty:
        return {"available": False}
    def rng(col: str) -> dict | None:
        s = w[col].dropna() if col in w else pd.Series(dtype=float)
        return {"min": round(float(s.min()), 1), "max": round(float(s.max()), 1), "mean": round(float(s.mean()), 1),
                "start": round(float(s.iloc[0]), 1), "end": round(float(s.iloc[-1]), 1)} if len(s) else None
    rain = w["rainfall"].fillna(False).astype(bool) if "rainfall" in w else pd.Series(False, index=w.index)
    return {"available": True, "n_observations": int(len(w)), "air_temp_c": rng("air_temp_c"),
            "track_temp_c": rng("track_temp_c"), "humidity_pct": rng("humidity_pct"),
            "wind_speed_ms": rng("wind_speed_ms"), "pressure_mbar": rng("pressure_mbar"),
            "rain_observed": bool(rain.any()), "rain_fraction_of_observations": round(float(rain.mean()), 3),
            "condition": "wet/mixed" if rain.any() else "dry"}


def weather_sensitivity(laps: pd.DataFrame) -> dict:
    """Within-driver OLS: lap_time ~ lap_number + tyre_age + track_temp (+ air_temp when it adds data)."""
    d = laps[laps["clean"] & laps["track_temp_c"].notna() & laps["tyre_age"].notna()].copy()
    d = d[~d["rainfall"].fillna(False).astype(bool)]
    if len(d) < 60 or d["track_temp_c"].nunique() < 4:
        return {"available": False, "reason": "Not enough dry clean laps with varying track temperature"}
    cols = ["lap_time_s", "lap_number", "tyre_age", "track_temp_c"]
    # Fixed effects per driver-and-compound remove pace/compound offsets
    grp = d["driver"] + "|" + d["compound"].fillna("?")
    dm = d[cols].astype(float) - d[cols].astype(float).groupby(grp).transform("mean")
    y = dm["lap_time_s"].to_numpy()
    X = dm[["lap_number", "tyre_age", "track_temp_c"]].to_numpy()
    if np.linalg.matrix_rank(X) < 3:
        return {"available": False, "reason": "Predictors are collinear in this session"}
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = max(1, len(y) - X.shape[1] - grp.nunique())
    sigma2 = float(resid @ resid) / dof
    se = np.sqrt(np.diag(sigma2 * np.linalg.inv(X.T @ X)))
    corr = float(np.corrcoef(dm["lap_number"], dm["track_temp_c"])[0, 1])
    names = ["lap_number_s_per_lap", "tyre_age_s_per_lap", "track_temp_s_per_degC"]
    return {"available": True, "n_laps": int(len(d)),
            "coefficients": {n: {"value": round(float(b), 4), "std_err": round(float(s), 4)}
                             for n, b, s in zip(names, beta, se)},
            "corr_lap_number_vs_track_temp": round(corr, 3),
            "caveat": "Observational association within one session; track temperature is correlated with "
                      "session progress, so treat the temperature coefficient as indicative, not causal."
                      + (" Collinearity with lap number is high." if abs(corr) > 0.8 else "")}


def wet_dry_effect(laps: pd.DataFrame) -> dict:
    """Median clean-lap difference between laps with and without rain, using only measured rainfall flags."""
    d = laps[laps["clean"] & laps["rainfall"].notna()]
    wet, dry = d[d["rainfall"].astype(bool)], d[~d["rainfall"].astype(bool)]
    if len(wet) < 10 or len(dry) < 10:
        return {"available": False, "n_wet": int(len(wet)), "n_dry": int(len(dry))}
    return {"available": True, "n_wet": int(len(wet)), "n_dry": int(len(dry)),
            "median_wet_s": round(float(wet["lap_time_s"].median()), 3),
            "median_dry_s": round(float(dry["lap_time_s"].median()), 3),
            "wet_minus_dry_s": round(float(wet["lap_time_s"].median() - dry["lap_time_s"].median()), 3),
            "caveat": "Includes tyre-compound and fuel differences between wet and dry laps."}
