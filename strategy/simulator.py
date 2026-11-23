"""Race strategy simulator built on a pace model fitted to the session's own clean laps.

Model (per clean lap):   t = base + offset[compound] + deg[compound] * tyre_age + fuel * lap_number + driver_effect
Everything is estimated from data (least squares with driver fixed effects) and reported with standard errors.
Quantities that are NOT measurable from lap data are returned under `assumptions` and labelled as such.
"""
from __future__ import annotations

import itertools
from dataclasses import dataclass

import numpy as np
import pandas as pd

COMPOUNDS = ["SOFT", "MEDIUM", "HARD"]
MIN_LAPS_PER_COMPOUND = 40
# Assumption (not measured): under a safety car the pit-lane loss is roughly halved because the field is slow.
SC_PIT_LOSS_FACTOR = 0.5
# Assumption: pace under a safety car is this multiple of green-flag pace.
SC_LAP_FACTOR = 1.4


@dataclass
class PaceModel:
    base_s: float
    fuel_s_per_lap: float
    offset_s: dict[str, float]
    deg_s_per_lap: dict[str, float]
    deg_se: dict[str, float]
    n_laps: dict[str, int]
    max_age: dict[str, int]
    assumed: list[str]
    residual_std_s: float

    def lap_time(self, compound: str, tyre_age: int, lap_number: int, deg_scale: float = 1.0) -> float:
        return (self.base_s + self.offset_s[compound] + self.deg_s_per_lap[compound] * deg_scale * tyre_age
                + self.fuel_s_per_lap * lap_number)


def fit_pace_model(laps: pd.DataFrame) -> PaceModel:
    d = laps[laps["clean"] & laps["tyre_age"].notna() & laps["lap_time_s"].notna()
             & laps["compound"].isin(COMPOUNDS)].copy()
    if len(d) < 100:
        raise ValueError("Not enough clean laps to fit a pace model (need >= 100)")
    present = [c for c in COMPOUNDS if (d["compound"] == c).sum() >= MIN_LAPS_PER_COMPOUND]
    if not present:
        raise ValueError("No compound has enough clean laps to fit")
    d = d[d["compound"].isin(present)]
    drivers = sorted(d["driver"].unique())
    cols, names = [], []
    for c in present:  # compound offsets (first compound is reference via the intercept)
        if c != present[0]:
            cols.append((d["compound"] == c).astype(float).values); names.append(f"off_{c}")
    for c in present:
        cols.append(((d["compound"] == c) * d["tyre_age"]).astype(float).values); names.append(f"deg_{c}")
    cols.append(d["lap_number"].astype(float).values); names.append("fuel")
    for drv in drivers[1:]:
        cols.append((d["driver"] == drv).astype(float).values); names.append(f"drv_{drv}")
    X = np.column_stack([np.ones(len(d)), *cols])
    y = d["lap_time_s"].astype(float).values
    beta, *_ = np.linalg.lstsq(X, y, rcond=None)
    resid = y - X @ beta
    dof = max(len(y) - X.shape[1], 1)
    sigma2 = float(resid @ resid / dof)
    cov = sigma2 * np.linalg.pinv(X.T @ X)
    se = np.sqrt(np.clip(np.diag(cov), 0, None))
    idx = {n: i + 1 for i, n in enumerate(names)}
    drv_mean = np.mean([0.0] + [beta[idx[f"drv_{x}"]] for x in drivers[1:]])
    offsets = {present[0]: 0.0, **{c: float(beta[idx[f"off_{c}"]]) for c in present[1:]}}
    deg = {c: float(beta[idx[f"deg_{c}"]]) for c in present}
    deg_se = {c: float(se[idx[f"deg_{c}"]]) for c in present}
    base = float(beta[0] + drv_mean)
    assumed: list[str] = []
    # Compounds without enough data: interpolate between measured compounds (SOFT<MEDIUM<HARD) and say so.
    for c in COMPOUNDS:
        if c in present:
            continue
        lo = [x for x in COMPOUNDS[:COMPOUNDS.index(c)] if x in present]
        hi = [x for x in COMPOUNDS[COMPOUNDS.index(c) + 1:] if x in present]
        if lo and hi:
            offsets[c] = (offsets[lo[-1]] + offsets[hi[0]]) / 2
            deg[c] = (deg[lo[-1]] + deg[hi[0]]) / 2
            how = f"interpolated between {lo[-1]} and {hi[0]}"
        else:
            ref = (lo or hi)[-1 if lo else 0]
            step = {"SOFT": -0.5, "MEDIUM": 0.0, "HARD": 0.5}
            offsets[c] = offsets[ref] + (step[c] - step[ref])
            deg[c] = deg[ref] * {"SOFT": 1.4, "MEDIUM": 1.0, "HARD": 0.8}[c] / {"SOFT": 1.4, "MEDIUM": 1.0, "HARD": 0.8}[ref]
            how = f"extrapolated from {ref}"
        deg_se[c] = float("nan")
        assumed.append(f"{c}: fewer than {MIN_LAPS_PER_COMPOUND} clean laps in this session; offset and degradation "
                       f"are ASSUMED ({how}), not measured, so {c} is excluded from recommended strategies")
    # Physical floor: tyres do not get faster with age in this model; negative fitted slopes (fuel burn confound) -> 0
    for c in present:
        if deg[c] < 0:
            assumed.append(f"{c}: fitted degradation {deg[c]:+.3f} s/lap is negative (fuel-burn confound); clamped to 0")
            deg[c] = 0.0
    return PaceModel(
        base_s=base, fuel_s_per_lap=float(beta[idx["fuel"]]), offset_s=offsets, deg_s_per_lap=deg, deg_se=deg_se,
        n_laps={c: int((d["compound"] == c).sum()) for c in COMPOUNDS},
        max_age={c: int(d.loc[d["compound"] == c, "tyre_age"].max()) if c in present else 0 for c in COMPOUNDS},
        assumed=assumed, residual_std_s=float(np.sqrt(sigma2)))


def simulate(model: PaceModel, stints: list[tuple[str, int]], pit_loss_s: float, deg_scale: float = 1.0,
             sc_lap: int | None = None, start_age: int = 0) -> dict:
    """stints: [(compound, n_laps), ...]. Returns total time and per-lap trace."""
    total, lap, trace = 0.0, 0, []
    for si, (comp, n) in enumerate(stints):
        for a in range(n):
            lap += 1
            t = model.lap_time(comp, a + (start_age if si == 0 else 0), lap, deg_scale)
            if sc_lap is not None and lap == sc_lap:
                t *= SC_LAP_FACTOR
            trace.append(t)
            total += t
        if si < len(stints) - 1:
            loss = pit_loss_s * (SC_PIT_LOSS_FACTOR if sc_lap is not None and abs((lap + 1) - sc_lap) <= 1 else 1.0)
            total += loss
    return {"total_s": total, "lap_times_s": trace, "n_stops": len(stints) - 1}


def _candidates(total_laps: int, max_stops: int, step: int, min_stint: int, compounds: list[str] = COMPOUNDS):
    for stops in range(1, max_stops + 1):
        for comps in itertools.product(compounds, repeat=stops + 1):
            if len(set(comps)) < 2:  # dry-race rule: at least two different compounds
                continue
            grids = range(min_stint, total_laps - min_stint * stops + 1, step)
            for cuts in itertools.combinations(grids, stops):
                lens = [cuts[0]] + [b - a for a, b in zip(cuts, cuts[1:])] + [total_laps - cuts[-1]]
                if min(lens) >= min_stint:
                    yield list(zip(comps, lens))


def optimise(model: PaceModel, total_laps: int, pit_loss_s: float, max_stops: int = 2, step: int = 2,
             min_stint: int = 8, top: int = 5, deg_scale: float = 1.0, sc_lap: int | None = None) -> list[dict]:
    out = []
    measured = [c for c in COMPOUNDS if model.n_laps.get(c, 0) >= MIN_LAPS_PER_COMPOUND]
    for stints in _candidates(total_laps, max_stops, step, min_stint, measured if len(measured) >= 2 else COMPOUNDS):
        # reject stints beyond what the data supports (extrapolating tyre wear is unreliable)
        over = [c for c, n in stints if n > model.max_age.get(c, 0) + 6 and model.max_age.get(c, 0) > 0]
        if over:
            continue
        r = simulate(model, stints, pit_loss_s, deg_scale, sc_lap)
        out.append({"stints": [{"compound": c, "laps": n} for c, n in stints], "n_stops": r["n_stops"],
                    "total_s": r["total_s"], "pit_laps": list(np.cumsum([n for _, n in stints])[:-1].astype(int))})
    out.sort(key=lambda r: r["total_s"])
    best = out[0]["total_s"] if out else 0.0
    for r in out:
        r["delta_to_best_s"] = r["total_s"] - best
    return out[:top]


def full_analysis(laps: pd.DataFrame, total_laps: int, pit_loss_s: float | None, pit_loss_source: str,
                  sc_lap: int | None = None, max_stops: int = 2) -> dict:
    model = fit_pace_model(laps)
    assumptions = list(model.assumed)
    if pit_loss_s is None:
        pit_loss_s, pit_loss_source = 22.0, "assumption"
        assumptions.append("Pit-lane loss of 22.0 s is a generic ASSUMPTION; it could not be measured for this session")
    if sc_lap is not None:
        assumptions.append(f"Safety-car scenario: pit loss x{SC_PIT_LOSS_FACTOR} and lap pace x{SC_LAP_FACTOR} are "
                           "ASSUMED factors, not measured")
    ranked = optimise(model, total_laps, pit_loss_s, max_stops, sc_lap=sc_lap)
    if not ranked:
        raise ValueError("No feasible strategies for these constraints")
    best = ranked[0]
    stints = [(s["compound"], s["laps"]) for s in best["stints"]]
    sens = []
    for label, kw in [("pit loss +3 s", dict(pit=pit_loss_s + 3)), ("pit loss -3 s", dict(pit=pit_loss_s - 3)),
                      ("degradation +30%", dict(deg=1.3)), ("degradation -30%", dict(deg=0.7))]:
        alt = optimise(model, total_laps, kw.get("pit", pit_loss_s), max_stops, deg_scale=kw.get("deg", 1.0),
                       sc_lap=sc_lap, top=1)[0]
        same = [(s["compound"], s["laps"]) for s in alt["stints"]] == stints
        sens.append({"scenario": label, "best_strategy": alt["stints"], "total_s": alt["total_s"],
                     "same_as_baseline_best": same})
    one_stop = next((r for r in ranked if r["n_stops"] == 1), None)
    two_stop = next((r for r in ranked if r["n_stops"] == 2), None)
    return {
        "model": {"base_lap_s": model.base_s, "fuel_s_per_lap": model.fuel_s_per_lap,
                  "compound_offset_s": model.offset_s, "degradation_s_per_lap": model.deg_s_per_lap,
                  "degradation_se": model.deg_se, "clean_laps_per_compound": model.n_laps,
                  "residual_std_s": model.residual_std_s, "max_observed_tyre_age": model.max_age},
        "pit_loss": {"seconds": pit_loss_s, "source": pit_loss_source},
        "total_laps": total_laps, "safety_car_lap": sc_lap,
        "ranked": [{**r, "total_s": float(r["total_s"]), "pit_laps": [int(x) for x in r["pit_laps"]]} for r in ranked],
        "recommended": best,
        "one_stop_vs_two_stop_delta_s": (None if not (one_stop and two_stop) else two_stop["total_s"] - one_stop["total_s"]),
        "sensitivity": sens, "assumptions": assumptions,
        "confidence_note": ("Differences smaller than ~2-3 s are within model uncertainty (residual std "
                            f"{model.residual_std_s:.2f} s per lap) and should be treated as ties. Traffic, overtaking "
                            "and tyre warm-up are not modelled."),
    }
