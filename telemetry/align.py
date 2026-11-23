"""Distance derivation and resampling onto a common distance grid."""
from __future__ import annotations

import numpy as np
import pandas as pd

STEP_DEFAULT_M = 5.0


def ensure_distance(df: pd.DataFrame) -> pd.DataFrame:
    """Add distance_m (trapezoidal integral of speed) when missing, or time_s when only distance exists.

    Integrated distance accumulates sensor/sampling error (typically ~1-2%); callers normalise lap
    length when comparing laps of the same circuit.
    """
    df = df.copy()
    if "distance_m" not in df:
        t = df["time_s"].to_numpy()
        v = df["speed_kph"].to_numpy() / 3.6
        d = np.concatenate([[0.0], np.cumsum((v[1:] + v[:-1]) / 2 * np.diff(t))])
        df["distance_m"] = d
    if "time_s" not in df:
        d = df["distance_m"].to_numpy()
        v = np.maximum(df["speed_kph"].to_numpy() / 3.6, 1.0)  # floor avoids division blow-up at standstill
        seg = np.diff(d) / ((v[1:] + v[:-1]) / 2)
        df["time_s"] = np.concatenate([[0.0], np.cumsum(seg)])
    return df


def resample_to_distance(df: pd.DataFrame, step_m: float = STEP_DEFAULT_M, length_m: float | None = None
                         ) -> pd.DataFrame:
    """Linear resample every channel on a regular distance grid 0..length.

    If `length_m` is given the lap's distance axis is rescaled to it first (lap-length normalisation).
    """
    df = ensure_distance(df)
    d = df["distance_m"].to_numpy(dtype=float)
    d = d - d[0]
    scale = 1.0
    if length_m is not None and d[-1] > 0:
        scale = length_m / d[-1]
        d = d * scale
    # strictly increasing distance is required for interpolation
    keep = np.concatenate([[True], np.diff(d) > 1e-9])
    d = d[keep]
    grid = np.arange(0.0, d[-1] + 1e-9, step_m)
    out = pd.DataFrame({"distance_m": grid})
    for col in df.columns:
        if col == "distance_m":
            continue
        y = df[col].to_numpy(dtype=float)[keep]
        if col in ("gear", "drs"):
            idx = np.searchsorted(d, grid, side="right") - 1
            out[col] = y[np.clip(idx, 0, len(y) - 1)]  # step channels: hold last value
        else:
            out[col] = np.interp(grid, d, y)
    out.attrs["distance_scale"] = scale
    return out
