"""Inference for the next-lap pace model, with SHAP explanations and an empirical error band."""
from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import shap

from ml.features import FEATURES, build_features

MODELS = Path(__file__).parent / "models"


class ModelUnavailable(RuntimeError):
    pass


@lru_cache(maxsize=1)
def _load():
    path = MODELS / "xgb_next_lap.joblib"
    if not path.exists():
        raise ModelUnavailable("Model not trained. Run `python -m ml.train`.")
    model = joblib.load(path)
    return model, shap.TreeExplainer(model), json.loads((MODELS / "metrics.json").read_text(encoding="utf-8"))


def model_info() -> dict:
    _, _, metrics = _load()
    return metrics


def predict_next_lap(laps: pd.DataFrame, driver: str, lap_number: int) -> dict:
    """Predict lap `lap_number` for `driver` from stored laps; requires clean laps n-1 (and ideally n-2)."""
    model, explainer, metrics = _load()
    g = laps[laps["driver"] == driver.upper()]
    if g.empty:
        raise ValueError(f"No laps for driver {driver}")
    # Build features as if lap_number were clean so a future/actual lap can be predicted from its history.
    hist = g[g["lap_number"] < lap_number].copy()
    probe = g[g["lap_number"] == lap_number].copy()
    if probe.empty:
        raise ValueError(f"Lap {lap_number} not present for {driver}: tyre/weather state is needed")
    probe["clean"] = True
    probe["lap_time_s"] = np.nan  # hide the answer so it cannot leak into `prev_vs_best_s`
    frame = pd.concat([hist, probe])
    feats = build_features(frame, int(laps["lap_number"].max()))
    row = feats[feats["lap_number"] == lap_number]
    if row.empty:
        raise ValueError(f"Cannot predict lap {lap_number}: previous lap is missing, not clean, or tyre data absent")
    x = row[FEATURES]
    delta = float(model.predict(x)[0])
    prev = float(row["prev_lap_time_s"].iloc[0])
    sv = explainer.shap_values(x)[0]
    contrib = sorted(({"feature": f, "value": None if pd.isna(x[f].iloc[0]) else float(x[f].iloc[0]),
                       "shap_s": float(s)} for f, s in zip(FEATURES, sv)), key=lambda c: -abs(c["shap_s"]))
    mae = metrics["cv"]["xgboost"]["mae_delta_s"]
    actual = g.loc[g["lap_number"] == lap_number, "lap_time_s"].iloc[0]
    return {
        "driver": driver.upper(), "lap": lap_number,
        "previous_lap_s": prev, "predicted_delta_s": delta, "predicted_lap_s": prev + delta,
        "baseline_previous_lap_s": prev,
        "typical_error_s": mae,
        "interval_note": f"Typical absolute error on unseen races was {mae:.2f} s (MAE, grouped CV). "
                         "Not a calibrated prediction interval.",
        "actual_lap_s": None if pd.isna(actual) else float(actual),
        "top_factors": contrib[:6],
        "base_value_s": float(np.ravel(explainer.expected_value)[0]),
    }
