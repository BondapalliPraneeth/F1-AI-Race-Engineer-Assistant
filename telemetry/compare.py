"""Lap-vs-lap telemetry comparison on a common distance grid.

Sign convention everywhere: delta = A - B. A positive time delta means A is SLOWER / has lost time.
A positive braking-point difference means A brakes LATER (further down the straight) than B.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd
from scipy.signal import find_peaks

from telemetry.align import ensure_distance, resample_to_distance

BRAKE_ON_PCT = 10.0
MIN_ZONE_LEN_M = 15.0
CORNER_PROMINENCE_KPH = 20.0
CORNER_WINDOW_M = 150.0
MAX_LENGTH_MISMATCH = 0.10


@dataclass
class BrakeZone:
    start_m: float
    end_m: float
    entry_speed_kph: float
    min_speed_kph: float


def braking_zones(grid: pd.DataFrame) -> list[BrakeZone]:
    """Contiguous distance ranges where brake >= BRAKE_ON_PCT, ignoring blips shorter than MIN_ZONE_LEN_M."""
    if "brake_pct" not in grid:
        return []
    on = (grid["brake_pct"].to_numpy() >= BRAKE_ON_PCT).astype(int)
    d = grid["distance_m"].to_numpy()
    v = grid["speed_kph"].to_numpy()
    edges = np.diff(np.concatenate([[0], on, [0]]))
    starts, ends = np.where(edges == 1)[0], np.where(edges == -1)[0] - 1
    zones = []
    for s, e in zip(starts, ends):
        if d[e] - d[s] >= MIN_ZONE_LEN_M:
            zones.append(BrakeZone(float(d[s]), float(d[e]), float(v[s]), float(v[s:e + 1].min())))
    return zones


def detect_corners(grid: pd.DataFrame) -> list[dict]:
    """Corner apexes = prominent local speed minima, with entry/exit sample windows."""
    d, v = grid["distance_m"].to_numpy(), grid["speed_kph"].to_numpy()
    step = float(np.median(np.diff(d)))
    idx, _ = find_peaks(-v, prominence=CORNER_PROMINENCE_KPH, distance=max(1, int(100 / step)))
    return [{"number": i + 1, "apex_m": float(d[k]), "apex_speed_kph": float(v[k])} for i, k in enumerate(idx)]


def _at(grid: pd.DataFrame, col: str, dist: float) -> float:
    return float(np.interp(dist, grid["distance_m"], grid[col]))


def _match_zones(za: list[BrakeZone], zb: list[BrakeZone], tol_m: float = 120.0) -> list[tuple[BrakeZone, BrakeZone]]:
    pairs, used = [], set()
    for a in za:
        best = min(((abs(a.start_m - b.start_m), j) for j, b in enumerate(zb) if j not in used),
                   default=None)
        if best and best[0] <= tol_m:
            used.add(best[1])
            pairs.append((a, zb[best[1]]))
    return pairs


def _acceleration(grid: pd.DataFrame) -> dict:
    t, v = grid["time_s"].to_numpy(), grid["speed_kph"].to_numpy() / 3.6
    a = np.gradient(v, t)
    full = (grid["throttle_pct"].to_numpy() >= 95) if "throttle_pct" in grid else np.zeros(len(grid), bool)
    res = {"full_throttle_pct_of_lap": round(float(full.mean() * 100), 1)}
    for lo, hi in ((0, 120), (120, 220), (220, 400)):
        m = full & (grid["speed_kph"].to_numpy() >= lo) & (grid["speed_kph"].to_numpy() < hi) & (a > 0)
        res[f"mean_accel_ms2_{lo}_{hi}kph"] = round(float(a[m].mean()), 2) if m.sum() >= 3 else None
    return res


def compare_laps(lap_a: pd.DataFrame, lap_b: pd.DataFrame, label_a: str = "A", label_b: str = "B",
                 lap_time_a: float | None = None, lap_time_b: float | None = None,
                 step_m: float = 5.0, n_minisectors: int = 10) -> dict:
    """Compare two cleaned single-lap telemetry frames. Returns plain-JSON-serialisable results."""
    a_raw, b_raw = ensure_distance(lap_a), ensure_distance(lap_b)
    len_a, len_b = float(a_raw["distance_m"].iloc[-1] - a_raw["distance_m"].iloc[0]), \
        float(b_raw["distance_m"].iloc[-1] - b_raw["distance_m"].iloc[0])
    if min(len_a, len_b) <= 0:
        raise ValueError("Lap has zero distance")
    if abs(len_a - len_b) / max(len_a, len_b) > MAX_LENGTH_MISMATCH:
        raise ValueError(
            f"Lap lengths differ by more than {MAX_LENGTH_MISMATCH:.0%} ({len_a:.0f} m vs {len_b:.0f} m); "
            "these do not look like laps of the same circuit")
    length = (len_a + len_b) / 2
    ga = resample_to_distance(a_raw, step_m, length)
    gb = resample_to_distance(b_raw, step_m, length)
    n = min(len(ga), len(gb))
    ga, gb = ga.iloc[:n].reset_index(drop=True), gb.iloc[:n].reset_index(drop=True)
    d = ga["distance_m"].to_numpy()

    delta_t = ga["time_s"].to_numpy() - gb["time_s"].to_numpy()  # cumulative, A - B
    speed_diff = ga["speed_kph"].to_numpy() - gb["speed_kph"].to_numpy()
    tot_a = lap_time_a if lap_time_a is not None else float(ga["time_s"].iloc[-1])
    tot_b = lap_time_b if lap_time_b is not None else float(gb["time_s"].iloc[-1])

    # mini-sectors
    edges = np.linspace(0, d[-1], n_minisectors + 1)
    minis = []
    for i in range(n_minisectors):
        t0 = float(np.interp(edges[i], d, delta_t))
        t1 = float(np.interp(edges[i + 1], d, delta_t))
        minis.append({"index": i + 1, "start_m": round(float(edges[i]), 1), "end_m": round(float(edges[i + 1]), 1),
                      "time_delta_s": round(t1 - t0, 4)})

    # braking
    za, zb = braking_zones(ga), braking_zones(gb)
    braking = []
    for a, b in _match_zones(za, zb):
        braking.append({
            "zone_start_a_m": round(a.start_m, 1), "zone_start_b_m": round(b.start_m, 1),
            "braking_point_diff_m": round(a.start_m - b.start_m, 1),
            "entry_speed_diff_kph": round(a.entry_speed_kph - b.entry_speed_kph, 1),
            "min_speed_diff_kph": round(a.min_speed_kph - b.min_speed_kph, 1),
        })

    # corners (apexes found on lap A; B measured at the same distance +/- 40 m)
    corners = []
    for c in detect_corners(ga):
        ap = c["apex_m"]
        lo, hi = max(0.0, ap - CORNER_WINDOW_M), min(d[-1], ap + CORNER_WINDOW_M)
        win_b = gb[(gb["distance_m"] >= ap - 40) & (gb["distance_m"] <= ap + 40)]
        apex_b = float(win_b["speed_kph"].min())
        corners.append({
            "corner": c["number"], "apex_m": round(ap, 1),
            "entry_speed_a_kph": round(_at(ga, "speed_kph", lo), 1), "entry_speed_b_kph": round(_at(gb, "speed_kph", lo), 1),
            "apex_speed_a_kph": round(c["apex_speed_kph"], 1), "apex_speed_b_kph": round(apex_b, 1),
            "exit_speed_a_kph": round(_at(ga, "speed_kph", hi), 1), "exit_speed_b_kph": round(_at(gb, "speed_kph", hi), 1),
            "time_delta_entry_s": round(float(np.interp(ap, d, delta_t) - np.interp(lo, d, delta_t)), 4),
            "time_delta_exit_s": round(float(np.interp(hi, d, delta_t) - np.interp(ap, d, delta_t)), 4),
        })

    result = {
        "labels": {"a": label_a, "b": label_b},
        "lap_time_a_s": round(tot_a, 3), "lap_time_b_s": round(tot_b, 3),
        "lap_time_delta_s": round(tot_a - tot_b, 3),
        "integrated_time_delta_s": round(float(delta_t[-1]), 3),
        "lap_length_m": round(length, 1),
        "distance_scale": {"a": round(float(ga.attrs.get("distance_scale", 1.0)), 4),
                           "b": round(float(gb.attrs.get("distance_scale", 1.0)), 4)},
        "max_speed_a_kph": round(float(ga["speed_kph"].max()), 1),
        "max_speed_b_kph": round(float(gb["speed_kph"].max()), 1),
        "minisectors": minis, "braking": braking, "corners": corners,
        "acceleration": {label_a: _acceleration(ga), label_b: _acceleration(gb)},
        "series": {  # decimated for transport; full-resolution grids stay server-side
            "distance_m": _round(d), "delta_t_s": _round(delta_t, 4), "speed_diff_kph": _round(speed_diff, 2),
            **{f"{ch}_{k}": _round(g[ch].to_numpy(), 2)
               for k, g in (("a", ga), ("b", gb)) for ch in ("speed_kph", "throttle_pct", "brake_pct", "rpm", "gear")
               if ch in g},
            **{f"{k}_{ch}": _round(g[ch].to_numpy(), 1)
               for k, g in (("a", ga), ("b", gb)) for ch in ("x", "y") if ch in g},
        },
    }
    result["explanations"] = explain(result)
    return result


def _round(x: np.ndarray, nd: int = 1) -> list[float]:
    return [round(float(v), nd) for v in x]


def explain(r: dict) -> list[str]:
    """Plain-language engineering reading of the numbers above (no values beyond those computed)."""
    a, b = r["labels"]["a"], r["labels"]["b"]
    out: list[str] = []
    dt = r["lap_time_delta_s"]
    who = a if dt < 0 else b
    out.append(f"{who} is faster by {abs(dt):.3f} s over the lap ({a}: {r['lap_time_a_s']:.3f} s, {b}: {r['lap_time_b_s']:.3f} s).")
    minis = r["minisectors"]
    worst = max(minis, key=lambda m: m["time_delta_s"])
    best = min(minis, key=lambda m: m["time_delta_s"])
    if worst["time_delta_s"] > 0.01:
        out.append(f"{a} loses the most time to {b} in mini-sector {worst['index']} "
                   f"({worst['start_m']:.0f}-{worst['end_m']:.0f} m): {worst['time_delta_s']:+.3f} s.")
    if best["time_delta_s"] < -0.01:
        out.append(f"{a} gains the most time on {b} in mini-sector {best['index']} "
                   f"({best['start_m']:.0f}-{best['end_m']:.0f} m): {best['time_delta_s']:+.3f} s.")
    later = [z for z in r["braking"] if z["braking_point_diff_m"] > 5]
    earlier = [z for z in r["braking"] if z["braking_point_diff_m"] < -5]
    if r["braking"]:
        out.append(f"Matched {len(r['braking'])} braking zones: {a} brakes later in {len(later)} and earlier in {len(earlier)}. "
                   "Later braking only helps if the minimum speed and exit speed are not compromised.")
    slow_exit = [c for c in r["corners"] if c["exit_speed_a_kph"] - c["exit_speed_b_kph"] < -3]
    if slow_exit:
        c = min(slow_exit, key=lambda c: c["exit_speed_a_kph"] - c["exit_speed_b_kph"])
        out.append(f"{a} has the largest exit-speed deficit at the corner near {c['apex_m']:.0f} m "
                   f"({c['exit_speed_a_kph'] - c['exit_speed_b_kph']:+.1f} km/h), which carries down the following straight.")
    out.append("Distance is integrated from speed and normalised to a common lap length, so metre positions "
               "are accurate to roughly +/-1-2% of the lap; time deltas are the more reliable quantity.")
    return out
