"""Multi-lap driver behaviour metrics: braking consistency and throttle application."""
from __future__ import annotations

import numpy as np
import pandas as pd

from telemetry.align import resample_to_distance
from telemetry.compare import _match_zones, braking_zones, detect_corners


def driver_profile(laps: list[pd.DataFrame], step_m: float = 5.0) -> dict:
    """Metrics across >=3 laps of one driver (frames need time_s, speed_kph, brake_pct, throttle_pct).

    * braking_consistency: std-dev (m) of the braking-point distance per matched braking zone.
    * throttle_pickup: distance after each apex until throttle first reaches 95 %, mean/std over laps.
    """
    if len(laps) < 3:
        raise ValueError("Need at least 3 laps to measure consistency")
    from telemetry.align import ensure_distance
    lengths = [float(ensure_distance(f)["distance_m"].iloc[-1]) for f in laps]
    length = float(np.median(lengths))
    grids = [resample_to_distance(f, step_m, length) for f in laps]
    ref = grids[int(np.argmin([abs(L - length) for L in lengths]))]
    ref_zones = braking_zones(ref)

    per_zone: list[list[float]] = [[] for _ in ref_zones]
    for g in grids:
        for rz, bz in _match_zones(ref_zones, braking_zones(g), tol_m=80.0):
            per_zone[ref_zones.index(rz)].append(bz.start_m)
    braking = [{"zone_start_ref_m": round(z.start_m, 1), "laps_matched": len(p),
                "braking_point_mean_m": round(float(np.mean(p)), 1) if p else None,
                "braking_point_std_m": round(float(np.std(p, ddof=1)), 2) if len(p) >= 3 else None}
               for z, p in zip(ref_zones, per_zone)]
    stds = [b["braking_point_std_m"] for b in braking if b["braking_point_std_m"] is not None]

    corners = detect_corners(ref)
    pickups = []
    for c in corners:
        vals = []
        for g in grids:
            after = g[(g["distance_m"] >= c["apex_m"]) & (g["distance_m"] <= c["apex_m"] + 400)]
            hit = after[after["throttle_pct"] >= 95] if "throttle_pct" in after else after.iloc[0:0]
            if len(hit):
                vals.append(float(hit["distance_m"].iloc[0] - c["apex_m"]))
        pickups.append({"corner": c["number"], "apex_m": round(c["apex_m"], 1), "laps_with_pickup": len(vals),
                        "pickup_distance_mean_m": round(float(np.mean(vals)), 1) if vals else None,
                        "pickup_distance_std_m": round(float(np.std(vals, ddof=1)), 1) if len(vals) >= 3 else None})
    pm = [p["pickup_distance_mean_m"] for p in pickups if p["pickup_distance_mean_m"] is not None]
    return {
        "laps_used": len(laps),
        "braking": braking, "mean_braking_point_std_m": round(float(np.mean(stds)), 2) if stds else None,
        "throttle_pickup": pickups, "mean_pickup_distance_m": round(float(np.mean(pm)), 1) if pm else None,
        "full_throttle_pct": round(float(np.mean([(g["throttle_pct"] >= 95).mean() * 100 for g in grids])), 1)
        if "throttle_pct" in grids[0] else None,
    }
