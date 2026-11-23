"""Measure pit-stop time loss from lap data (a MEASURED quantity, with its sample size)."""
from __future__ import annotations

import numpy as np
import pandas as pd


def measure_pit_loss(laps: pd.DataFrame, window: int = 5, min_stops: int = 5) -> dict:
    """Median excess time of (in-lap + out-lap) over two reference laps, per stop under green-flag running.

    reference = median `clean` lap time of the same driver within +/-`window` laps (in/out laps excluded).
    Stops with a neutralised in/out lap or no reference are skipped. Returns {'median_s', 'n_stops', ...}.
    """
    losses: list[float] = []
    for drv, g in laps.groupby("driver_number"):
        g = g.set_index("lap_number")
        for lap in g.index[g["is_pit_in"]]:
            if lap + 1 not in g.index:
                continue
            a, b = g.loc[lap], g.loc[lap + 1]
            if a["neutralised"] or b["neutralised"] or pd.isna(a["lap_time_s"]) or pd.isna(b["lap_time_s"]):
                continue
            near = g[(g["clean"]) & (abs(g.index - lap) <= window + 1)]
            if len(near) < 3:
                continue
            losses.append(float(a["lap_time_s"] + b["lap_time_s"] - 2 * near["lap_time_s"].median()))
    if len(losses) < min_stops:
        return {"median_s": None, "n_stops": len(losses)}
    arr = np.array(losses)
    # Drop gross outliers (slow stops, stacked cars) to estimate a typical stop.
    q1, q3 = np.percentile(arr, [25, 75])
    kept = arr[(arr >= q1 - 1.5 * (q3 - q1)) & (arr <= q3 + 1.5 * (q3 - q1))]
    return {"median_s": round(float(np.median(kept)), 2), "n_stops": int(len(arr)),
            "n_used": int(len(kept)), "p25_s": round(float(q1), 2), "p75_s": round(float(q3), 2)}
