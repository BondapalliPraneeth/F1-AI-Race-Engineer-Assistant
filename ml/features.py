"""Feature engineering for next-lap pace prediction.

Task: given a driver's recent clean laps and the current tyre/fuel/weather state, predict the NEXT clean lap time.
The target is expressed as a delta to the driver's previous clean lap (`delta_s`), which removes circuit length and
car-pace offsets so the model generalises to circuits it has never seen. All features are available before the lap
starts (no leakage): lag features use only earlier laps.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]
FEATURES = [
    "tyre_age", "lap_frac", "lap_number", "compound_soft", "compound_medium", "compound_hard",
    "track_temp_c", "air_temp_c", "humidity_pct", "wind_speed_ms", "rainfall",
    "prev_delta_s", "roll3_delta_s", "prev_vs_best_s", "tyre_age_x_temp",
]


def build_features(laps: pd.DataFrame, total_laps: int | None = None) -> pd.DataFrame:
    """One row per (driver, lap) where lap n and lap n-1 are both clean."""
    rows = []
    total = total_laps or int(laps["lap_number"].max())
    key = "driver_number" if "driver_number" in laps.columns else "driver"
    for drv, g in laps.sort_values("lap_number").groupby(key):
        g = g.set_index("lap_number")
        if not g["clean"].any():
            continue
        best = g.loc[g["clean"], "lap_time_s"].min()
        for n in g.index:
            if n - 1 not in g.index or not g.at[n, "clean"] or not g.at[n - 1, "clean"]:
                continue
            cur, prev = g.loc[n], g.loc[n - 1]
            if cur["compound"] not in COMPOUNDS or pd.isna(cur["tyre_age"]):
                continue
            hist = g.loc[[i for i in (n - 1, n - 2, n - 3) if i in g.index]]
            hist = hist[hist["clean"]]
            diffs = hist["lap_time_s"].diff().dropna()
            have_n2 = n - 2 in g.index and bool(g.at[n - 2, "clean"])
            tt = cur["track_temp_c"]
            rows.append({
                "driver": cur["driver"], "lap_number": n,
                "tyre_age": float(cur["tyre_age"]), "lap_frac": n / total,
                "compound_soft": cur["compound"] == "SOFT", "compound_medium": cur["compound"] == "MEDIUM",
                "compound_hard": cur["compound"] == "HARD",
                "track_temp_c": tt, "air_temp_c": cur["air_temp_c"],
                "humidity_pct": cur["humidity_pct"], "wind_speed_ms": cur["wind_speed_ms"],
                "rainfall": float(bool(cur["rainfall"])),
                "prev_delta_s": float(prev["lap_time_s"] - g.at[n - 2, "lap_time_s"]) if have_n2 else np.nan,
                "roll3_delta_s": float(diffs.mean()) if len(diffs) else np.nan,
                "prev_vs_best_s": float(prev["lap_time_s"] - best),
                "tyre_age_x_temp": float(cur["tyre_age"]) * float(tt) if pd.notna(tt) else np.nan,
                "prev_lap_time_s": float(prev["lap_time_s"]), "lap_time_s": float(cur["lap_time_s"]),
                "delta_s": float(cur["lap_time_s"] - prev["lap_time_s"]),
            })
    df = pd.DataFrame(rows)
    for c in ("compound_soft", "compound_medium", "compound_hard"):
        if c in df:
            df[c] = df[c].astype(float)
    return df


def build_dataset(session_keys: list[int], root: str = "data/sample") -> pd.DataFrame:
    from ingestion.loader import load_session
    parts = []
    for k in session_keys:
        f = build_features(load_session(k, root).laps)
        f["session_key"] = k
        parts.append(f)
    out = pd.concat(parts, ignore_index=True)
    # Drop implausible deltas (unflagged traffic/yellows): |delta| > 5 s
    return out[out["delta_s"].abs() <= 5.0].reset_index(drop=True)
